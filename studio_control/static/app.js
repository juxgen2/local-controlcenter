"use strict";
let STATE = null;
let currentTab = "overview";
let sortKey = "name", sortDir = 1;
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtBytes = (b) => {
  if (b == null) return "—";
  let value = Number(b);
  if (!Number.isFinite(value) || value < 0) return "—";
  const units = ["B", "Ko", "Mo", "Go", "To"];
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit += 1; }
  return `${value.toFixed(unit > 1 ? 1 : 0)} ${units[unit]}`;
};
const fmtUptime = (s) => s == null ? "—" : s < 60 ? s + "s" : s < 3600 ? Math.floor(s / 60) + "m " + (s % 60) + "s" : s < 86400 ? Math.floor(s / 3600) + "h " + Math.floor((s % 3600) / 60) + "m" : Math.floor(s / 86400) + "j " + Math.floor((s % 86400) / 3600) + "h";
function servicePorts(v) {
  const observed = v.observed_ports || [];
  const expected = v.ports || [];
  const live = v.live?.ports || [];
  return observed.length ? observed : expected.length ? expected : live;
}
function memoryPercent(rss) {
  const total = Number(STATE?.stats?.memory_total);
  const value = Number(rss);
  if (rss == null || !Number.isFinite(value) || value < 0 || !Number.isFinite(total) || total <= 0) return null;
  return value / total * 100;
}
function ramCell(live) {
  const percent = memoryPercent(live.rss);
  const width = percent == null ? 0 : Math.min(100, percent);
  const label = percent == null ? "—" : `${percent.toFixed(1)} %`;
  return `<div class="ram-readout"><span class="ram-percent">${label}</span><span class="muted">${fmtBytes(live.rss)}</span></div>
    <div class="ram-gauge"><span style="width:${width.toFixed(2)}%"></span></div>`;
}
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden"); clearTimeout(toast._h); toast._h = setTimeout(() => t.classList.add("hidden"), 3500); }
function techIcon(tech) { return { Python: "🐍", "Node.js": "🟢", Java: "☕", Docker: "🐳", Ruby: "💎", Go: "🔵", PHP: "🐘", PostgreSQL: "🐘", MySQL: "🐬", Redis: "🔴", Nginx: "🌐" }[tech] || "⚙️"; }
async function api(path, opts = {}) { const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts }); const data = await r.json().catch(() => ({})); if (!r.ok) throw new Error(data.error?.message || data.error || r.statusText); return data; }
function statusBadge(s) { return `<span class="status ${esc(s)}">${esc(s)}</span>`; }
function healthBadge(v) { return v.health_status ? `<span class="status ${esc(v.health_status)}">${esc(v.health_status)}</span>` : "—"; }
function displayName(v) { return v.name || v.live?.name || "Service"; }

async function refresh() {
  try { STATE = await api("/api/state"); render(); } catch (e) { toast("Échec du scan : " + e.message); }
}
function render() {
  if (!STATE) return;
  const d = STATE.docker;
  const badge = $("#docker-badge");
  badge.textContent = d.available ? `Docker ${d.version || ""}` : "Docker indisponible";
  badge.className = "badge " + (d.available ? "ok" : "bad");
  renderOverview(); renderProjects(); renderServices(); renderPorts(); renderDocker();
}
function renderOverview() {
  const s = STATE.stats || {}, c = STATE.counts;
  const dockerOk = STATE.docker.available;
  const unhealthy = STATE.services.filter((v) => v.health_status === "unhealthy" || v.status === "error").length;
  $("#stat-cards").innerHTML = [
    ["Projets", c.projects ?? STATE.projects.length, "inventaire"],
    ["Services actifs", c.active, "en cours d'exécution"],
    ["À surveiller", unhealthy, "erreur ou unhealthy"],
    ["Ports occupés", c.ports, "TCP"],
    ["CPU", (s.cpu_percent ?? "—") + " %", ""],
    ["RAM", fmtBytes(s.memory_used), (s.memory_percent ?? "—") + " %"],
  ].map(([l, v, sub]) => `<div class="card"><div class="label">${esc(l)}</div><div class="value">${esc(v)}</div><div class="sub">${esc(sub)}</div></div>`).join("");
  const activeProjects = (STATE.projects || []).filter((p) => p.running_count > 0).slice(0, 6);
  $("#overview-projects").innerHTML = activeProjects.length ? activeProjects.map(projectCard).join("") : '<div class="empty">Aucun projet actif.</div>';
  const running = STATE.services.filter((v) => v.status === "running" && v.kind !== "desktop");
  $("#overview-services").innerHTML = running.length ? servicesTable(running) : '<div class="empty">Aucun service actif.</div>';
  const sys = $("#system-services");
  sys.innerHTML = $("#show-system").checked
    ? `<table><thead><tr><th>Processus</th><th>PID</th><th>Ports</th><th>CPU</th><th>RAM</th></tr></thead><tbody>${
        STATE.system_services.map((s) => `<tr><td>${esc(s.name)}</td><td>${s.pid}</td><td>${esc(s.ports.join(", "))}</td><td>${s.cpu} %</td><td>${ramCell(s)}</td></tr>`).join("")
      }</tbody></table>`
    : '<div class="empty">Services système masqués.</div>';
}
function projectCard(p) {
  const desc = p.short_description || "Description en attente d’analyse.";
  const services = (p.services || []).slice(0, 5).map((s) => `<li>${esc(displayName(s))} — ${esc(s.status)}${s.health_status ? " / " + esc(s.health_status) : ""}</li>`).join("");
  return `<article class="project-card" data-project="${p.id}">
    <header><strong>${esc(p.name)}</strong><span class="muted">${p.running_count}/${p.service_count}</span></header>
    <p>${esc(desc)}</p>
    <ul>${services || "<li class='muted'>Aucun service rattaché</li>"}</ul>
    <div class="actions">
      <button class="btn sm" data-analyze="${p.id}">Analyser</button>
    </div>
  </article>`;
}
function renderProjects() {
  const q = ($("#project-search")?.value || $("#global-search")?.value || "").toLowerCase();
  const runningOnly = $("#filter-project-running")?.checked;
  let list = STATE.projects || [];
  if (q) list = list.filter((p) => `${p.name} ${p.short_description} ${p.path}`.toLowerCase().includes(q));
  if (runningOnly) list = list.filter((p) => p.running_count > 0);
  $("#projects-view").innerHTML = list.length ? list.map(projectCard).join("") : '<div class="empty">Aucun projet. Ajoutez un dossier dans Settings.</div>';
}
function actionButtons(v) {
  const running = v.status === "running";
  const canStart = Boolean(v.start_command && v.start_command_validated);
  const button = (act, icon, label, { danger = false, ghost = false, disabled = false, title = "" } = {}) =>
    `<button class="btn sm icon${danger ? " danger" : ""}${ghost ? " ghost" : ""}" data-act="${act}" data-id="${v.id}" title="${esc(title || label)}" ${disabled ? "disabled" : ""}>${icon}</button>`;
  return `<div class="actions">
    ${v.url || v.live?.url ? button("open", "↗", "Ouvrir") : ""}
    ${button("start", "▶", "Démarrer", { disabled: running || !canStart, title: canStart ? "Démarrer" : "Commande non validée" })}
    ${button("stop", "■", "Arrêter", { danger: true, disabled: !running })}
    ${button("restart", "↻", "Redémarrer", { disabled: !canStart, title: canStart ? "Redémarrer" : "Commande non validée" })}
    ${button("detail", "⋯", "Détail", { ghost: true })}
  </div>`;
}
function sortableHeader(key, label) {
  const active = sortKey === key;
  return `<th data-sort="${key}" class="sortable${active ? " sorted" : ""}">${label}</th>`;
}
function sortServiceList(list) {
  const keyFn = {
    name: (v) => displayName(v).toLowerCase(), type: (v) => v.type, project: (v) => (v.project_name || "").toLowerCase(),
    ports: (v) => ([...servicePorts(v)].sort((a, b) => a - b)[0] ?? null),
    status: (v) => v.status, cpu: (v) => v.live?.cpu ?? null, rss: (v) => v.live?.rss ?? null, uptime: (v) => v.live?.uptime ?? null,
  };
  const k = keyFn[sortKey] || keyFn.name;
  return [...list].sort((a, b) => {
    const va = k(a), vb = k(b);
    if (va == null && vb == null) return 0;
    if (va == null) return 1;
    if (vb == null) return -1;
    return (va < vb ? -1 : va > vb ? 1 : 0) * sortDir;
  });
}
function servicesTable(list) {
  if (!list.length) return '<div class="empty">Aucun service.</div>';
  list = sortServiceList(list);
  return `<table><thead><tr>
    ${sortableHeader("name", "Service")}${sortableHeader("project", "Projet")}${sortableHeader("status", "Runtime")}
    <th>Health</th>${sortableHeader("ports", "Ports")}${sortableHeader("cpu", "CPU")}${sortableHeader("rss", "RAM")}
    ${sortableHeader("uptime", "Uptime")}<th>Agent</th><th>Actions</th></tr></thead><tbody>${
    list.map((v) => {
      const live = v.live || {};
      return `<tr class="clickable" data-row="${v.id}">
        <td><button class="copy-btn" data-fav="${v.id}">${v.favorite ? "★" : "☆"}</button> ${techIcon(live.technology || "")} <strong>${esc(displayName(v))}</strong>
          <div class="muted">${esc(v.short_description || v.live?.name || "")}</div></td>
        <td>${esc(v.project_name || "—")}</td>
        <td>${statusBadge(v.status)}</td>
        <td>${healthBadge(v)}</td>
        <td>${esc(servicePorts(v).join(", ") || "—")}</td>
        <td>${live.cpu ?? "—"} %</td><td>${ramCell(live)}</td><td>${fmtUptime(live.uptime)}</td>
        <td>${esc(v.management_level || "read_only")}</td>
        <td>${actionButtons(v)}</td></tr>`;
    }).join("")}</tbody></table>`;
}
function renderServices() {
  const q = ($("#search").value || $("#global-search")?.value || "").toLowerCase();
  const tech = $("#filter-tech").value;
  const status = $("#filter-status").value;
  const favOnly = $("#filter-favorites").checked;
  const hideDesktop = $("#hide-desktop")?.checked;
  let list = STATE.services.filter((v) => {
    const hay = `${v.name} ${v.cwd} ${v.project_name} ${v.short_description} ${v.description} ${v.type} ${v.live?.technology || ""} ${(v.tags || []).join(" ")}`.toLowerCase();
    if (q && !hay.includes(q)) return false;
    if (tech && (v.live?.technology || v.type) !== tech) return false;
    if (status && v.status !== status) return false;
    if (favOnly && !v.favorite) return false;
    if (hideDesktop && v.kind === "desktop") return false;
    return true;
  });
  $("#services-table").innerHTML = servicesTable(list);
  const techs = [...new Set(STATE.services.map((v) => v.live?.technology || v.type).filter(Boolean))].sort();
  const sel = $("#filter-tech");
  if (sel.dataset.built !== techs.join("|")) { sel.dataset.built = techs.join("|"); sel.innerHTML = '<option value="">Toutes technologies</option>' + techs.map((t) => `<option>${esc(t)}</option>`).join(""); }
}
function renderPorts() {
  const q = ($("#port-search").value || "").toLowerCase();
  const rows = STATE.ports.filter((p) => !q || `${p.port} ${p.process} ${p.technology} ${p.address}`.toLowerCase().includes(q));
  $("#ports-table").innerHTML = rows.length
    ? `<table><thead><tr><th>Port</th><th>Adresse</th><th>Processus</th><th>PID</th><th>Technologie</th><th>Type</th></tr></thead><tbody>${
        rows.map((p) => `<tr><td><strong>${p.port}</strong></td><td class="mono">${esc(p.address)}</td><td>${esc(p.process)}</td><td>${p.pid}</td><td>${esc(p.technology)}</td><td>${p.system ? "Système" : "Application"}</td></tr>`).join("")
      }</tbody></table>`
    : '<div class="empty">Aucun port trouvé.</div>';
}
function renderDocker() {
  const d = STATE.docker;
  if (!d.available) {
    $("#docker-view").innerHTML = `<div class="empty">Docker indisponible — ${esc(d.error || "daemon arrêté")}. Studio Control continue de fonctionner.</div>`;
    return;
  }
  const projHtml = (d.projects || []).map((p) => `<div class="project"><h3>${esc(p.name)}</h3>
    <div class="muted mono">${esc(p.working_dir || "")}</div>
    <div class="actions" style="margin-top:8px">
      <button class="btn sm" data-compose-act="up" data-project="${esc(p.name)}">Up</button>
      <button class="btn sm danger" data-compose-act="down" data-project="${esc(p.name)}">Down</button>
      <button class="btn sm" data-compose-act="restart" data-project="${esc(p.name)}">Restart</button>
    </div></div>`).join("");
  const rows = (d.containers || []).map((c) => `<tr>
    <td>${esc(c.name)}</td><td class="mono">${esc(c.image)}</td><td>${esc(c.ports.join(", ") || "—")}</td>
    <td>${statusBadge(c.running ? "running" : "stopped")}</td>
    <td><div class="actions">
      <button class="btn sm" data-docker-act="start" data-name="${esc(c.name)}" ${c.running ? "disabled" : ""}>Start</button>
      <button class="btn sm danger" data-docker-act="stop" data-name="${esc(c.name)}" ${c.running ? "" : "disabled"}>Stop</button>
      <button class="btn sm" data-docker-act="restart" data-name="${esc(c.name)}">Restart</button>
      <button class="btn sm ghost" data-docker-act="logs" data-name="${esc(c.name)}">Logs</button>
    </div></td></tr>`).join("");
  $("#docker-view").innerHTML = `${projHtml}<table><thead><tr><th>Conteneur</th><th>Image</th><th>Ports</th><th>Statut</th><th>Actions</th></tr></thead><tbody>${rows || '<tr><td colspan="5" class="muted">Aucun conteneur.</td></tr>'}</tbody></table>`;
}
function renderLlmStatus(data) {
  $("#llm-address").value = data.address;
  const status = $("#llm-status");
  status.className = `api-status ${data.available ? "available" : "unavailable"}`;
  status.querySelector(".api-status-label").textContent = data.available ? "API disponible" : "API indisponible";
  $("#llm-model").textContent = data.model || (data.available ? "Aucun modèle chargé" : "—");
  $("#llm-error").textContent = data.error || "";
  const models = data.models || [];
  $("#llm-model-select").innerHTML = models.map((m) => `<option>${esc(m)}</option>`).join("") || "<option value=''>Aucun modèle</option>";
  $("#llm-inventory").textContent = models.length ? `${models.length} modèle(s) chargé(s)` : "";
}
async function refreshLlmStatus() {
  try { renderLlmStatus(await api("/api/llm/status")); }
  catch (e) { $("#llm-error").textContent = e.message; }
}
async function refreshActivity() {
  const data = await api("/api/audit");
  $("#activity-view").innerHTML = data.events?.length
    ? `<table><thead><tr><th>Quand</th><th>Acteur</th><th>Action</th><th>Résultat</th><th>Erreur</th></tr></thead><tbody>${
        data.events.map((e) => `<tr><td>${new Date(e.at * 1000).toLocaleString()}</td><td>${esc(e.actor)}</td><td>${esc(e.action)}</td><td>${esc(e.result)}</td><td>${esc(e.error || "")}</td></tr>`).join("")
      }</tbody></table>`
    : '<div class="empty">Aucune activité.</div>';
}
async function refreshRoots() {
  const data = await api("/api/discovery/roots");
  $("#roots-view").innerHTML = data.roots?.length
    ? `<ul>${data.roots.map((r) => `<li class="mono">${esc(r.path)} <button class="btn sm danger" data-del-root="${r.id}">Retirer</button></li>`).join("")}</ul>`
    : '<div class="empty">Aucun dossier configuré. Le scan disque reste inactif par défaut.</div>';
}
function openDetail(id) {
  const v = STATE.services.find((s) => s.id === Number(id));
  if (!v) return;
  const live = v.live || {};
  const drawer = $("#drawer");
  drawer.innerHTML = `<button class="btn ghost" id="drawer-close">Fermer</button>
    <h3>${esc(displayName(v))}</h3>
    <p class="muted">${esc(v.project_name || "")} · ${esc(v.short_description || "")}</p>
    <dl class="kv">
      <dt>Runtime</dt><dd>${statusBadge(v.status)}</dd>
      <dt>Health</dt><dd>${healthBadge(v)}</dd>
      <dt>PID</dt><dd>${live.pid ?? v.last_pid ?? "—"}</dd>
      <dt>Ports</dt><dd>${esc((v.observed_ports || v.ports || []).join(", ") || "—")}</dd>
      <dt>Répertoire</dt><dd class="mono">${esc(v.cwd || "—")}</dd>
      <dt>Commande</dt><dd class="mono">${esc(v.command_display || "—")}</dd>
      <dt>Démarrage</dt><dd class="mono">${esc(v.start_command_display || v.start_command || "—")}</dd>
      <dt>Agent</dt><dd>${esc(v.management_level || "read_only")} / ${esc(v.agent_policy || "deny")}</dd>
    </dl>
    <div class="actions">
      <button class="btn" data-act="edit" data-id="${v.id}">Modifier</button>
      <button class="btn" data-act="logs" data-id="${v.id}">Logs</button>
      <button class="btn" data-act="diagnose" data-id="${v.id}">Diagnose</button>
      <button class="btn danger" data-act="delete" data-id="${v.id}">Retirer</button>
    </div>
    <div id="detail-logs" style="margin-top:14px"></div>`;
  drawer.classList.remove("hidden");
  $("#drawer-close").onclick = () => drawer.classList.add("hidden");
}
function openEditModal(v) {
  const m = $("#modal");
  m.innerHTML = `<div class="modal" role="dialog">
    <h3>${v ? "Modifier" : "Ajouter"} un service</h3>
    <label>Nom *</label><input id="f-name" value="${esc(v?.name || "")}">
    <label>Description</label><input id="f-description" value="${esc(v?.description || "")}">
    <label>Type</label><select id="f-type">${["native", "docker", "compose"].map((t) => `<option ${v?.type === t ? "selected" : ""}>${t}</option>`).join("")}</select>
    <label>Répertoire</label><input id="f-cwd" class="mono" value="${esc(v?.cwd || "")}">
    <label>Commande de démarrage</label><input id="f-start" class="mono" value="${esc(v?.start_command || "")}">
    <label><input type="checkbox" id="f-validated" ${v?.start_command_validated ? "checked" : ""}> Commande validée</label>
    <label>Niveau</label><select id="f-level">${["managed", "protected", "read_only", "system"].map((t) => `<option ${v?.management_level === t ? "selected" : ""}>${t}</option>`).join("")}</select>
    <label>Politique agent</label><select id="f-policy"><option value="deny" ${v?.agent_policy !== "allow" ? "selected" : ""}>deny</option><option value="allow" ${v?.agent_policy === "allow" ? "selected" : ""}>allow</option></select>
    <label>Ports</label><input id="f-ports" value="${esc((v?.ports || []).join(", "))}">
    <label>URL</label><input id="f-url" value="${esc(v?.url || "")}">
    <div class="row"><button class="btn ghost" id="m-cancel">Annuler</button><button class="btn primary" id="m-save">Enregistrer</button></div>
  </div>`;
  m.classList.remove("hidden");
  $("#m-cancel").onclick = () => m.classList.add("hidden");
  $("#m-save").onclick = async () => {
    const payload = {
      name: $("#f-name").value.trim(), description: $("#f-description").value, type: $("#f-type").value,
      cwd: $("#f-cwd").value, start_command: $("#f-start").value, start_command_validated: $("#f-validated").checked,
      management_level: $("#f-level").value, agent_policy: $("#f-policy").value, ports: $("#f-ports").value, url: $("#f-url").value,
    };
    try {
      if (v) await api(`/api/services/${v.id}`, { method: "PATCH", body: JSON.stringify(payload) });
      else await api("/api/services", { method: "POST", body: JSON.stringify(payload) });
      m.classList.add("hidden"); toast("Service enregistré"); refresh();
    } catch (e) { toast(e.message); }
  };
}
document.addEventListener("click", (e) => {
  const tab = e.target.closest("[data-tab]");
  if (tab) {
    currentTab = tab.dataset.tab;
    document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b === tab));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === "tab-" + currentTab));
    if (currentTab === "ai") refreshLlmStatus();
    if (currentTab === "activity") refreshActivity().catch((err) => toast(err.message));
    if (currentTab === "settings") refreshRoots().catch((err) => toast(err.message));
    return;
  }
  const sortTh = e.target.closest("th[data-sort]");
  if (sortTh) { const k = sortTh.dataset.sort; sortDir = sortKey === k ? -sortDir : 1; sortKey = k; render(); return; }
  const fav = e.target.closest("[data-fav]");
  if (fav) {
    const v = STATE.services.find((s) => s.id === Number(fav.dataset.fav));
    api(`/api/services/${fav.dataset.fav}`, { method: "PATCH", body: JSON.stringify({ favorite: !(v?.favorite) }) }).then(() => refresh()).catch((err) => toast(err.message));
    return;
  }
  const analyze = e.target.closest("[data-analyze]");
  if (analyze) {
    api(`/api/projects/${analyze.dataset.analyze}/analyze`, { method: "POST", body: "{}" }).then(() => toast("Analyse en file")).catch((err) => toast(err.message));
    return;
  }
  const delRoot = e.target.closest("[data-del-root]");
  if (delRoot) {
    api(`/api/discovery/roots/${delRoot.dataset.delRoot}`, { method: "DELETE" }).then(() => refreshRoots()).catch((err) => toast(err.message));
    return;
  }
  const cAct = e.target.closest("[data-compose-act]");
  if (cAct) {
    const action = cAct.dataset.composeAct, project = cAct.dataset.project;
    if (action === "down" && !confirm(`Arrêter le projet Compose ${project} ?`)) return;
    api(`/api/docker/projects/${encodeURIComponent(project)}/${action}`, { method: "POST", body: "{}" }).then(() => { toast(`${action} ${project}`); refresh(); }).catch((err) => toast(err.message));
    return;
  }
  const dAct = e.target.closest("[data-docker-act]");
  if (dAct) {
    const name = dAct.dataset.name, action = dAct.dataset.dockerAct;
    if (action === "logs") {
      api(`/api/docker/containers/${encodeURIComponent(name)}/logs`).then((r) => {
        $("#modal").innerHTML = `<div class="modal"><h3>Logs — ${esc(name)}</h3><pre class="logs">${esc(r.logs || r.error || "Aucun log.")}</pre><div class="row"><button class="btn" id="modal-close">Fermer</button></div></div>`;
        $("#modal").classList.remove("hidden");
        $("#modal-close").onclick = () => $("#modal").classList.add("hidden");
      }).catch((err) => toast(err.message));
      return;
    }
    if (action === "stop" && !confirm(`Arrêter le conteneur ${name} ?`)) return;
    api(`/api/docker/containers/${encodeURIComponent(name)}/${action}`, { method: "POST", body: "{}" }).then(() => { toast(`${action} ${name}`); refresh(); }).catch((err) => toast(err.message));
    return;
  }
  const act = e.target.closest("[data-act]");
  if (act) {
    const v = STATE.services.find((s) => s.id === Number(act.dataset.id));
    if (act.dataset.act === "open") { const url = v?.url || v?.live?.url; if (url) window.open(url, "_blank", "noopener"); return; }
    if (act.dataset.act === "detail") { openDetail(act.dataset.id); return; }
    if (act.dataset.act === "edit") { openEditModal(v); return; }
    if (act.dataset.act === "logs") { openDetail(act.dataset.id); api(`/api/services/${act.dataset.id}/logs`).then((r) => { $("#detail-logs").innerHTML = `<pre class="logs">${esc(r.logs || r.note || "")}</pre>`; }); return; }
    if (act.dataset.act === "diagnose") { api(`/api/services/${act.dataset.id}/diagnose`).then((r) => toast((r.findings || []).map((f) => f.message).join(" · "))); return; }
    if (act.dataset.act === "delete") {
      if (!confirm(`Retirer « ${v.name} » du registre ?`)) return;
      api(`/api/services/${v.id}`, { method: "DELETE" }).then(() => { $("#drawer").classList.add("hidden"); refresh(); }).catch((err) => toast(err.message));
      return;
    }
    if (["start", "stop", "restart"].includes(act.dataset.act)) {
      api(`/api/services/${v.id}/${act.dataset.act}`, { method: "POST", body: JSON.stringify({ confirm: true }) })
        .then(() => { toast(`${act.dataset.act} OK`); refresh(); }).catch((err) => toast(err.message));
      return;
    }
  }
  const row = e.target.closest("[data-row]");
  if (row && !e.target.closest("button")) openDetail(row.dataset.row);
});
["search", "port-search", "project-search", "global-search"].forEach((id) => $("#" + id)?.addEventListener("input", () => render()));
$("#filter-tech").addEventListener("change", renderServices);
$("#filter-status").addEventListener("change", renderServices);
$("#filter-favorites").addEventListener("change", renderServices);
$("#hide-desktop")?.addEventListener("change", renderServices);
$("#filter-project-running")?.addEventListener("change", renderProjects);
$("#show-system").addEventListener("change", renderOverview);
$("#llm-settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const data = await api("/api/llm/settings", { method: "PATCH", body: JSON.stringify({ address: $("#llm-address").value, model: $("#llm-model-select").value }) });
    renderLlmStatus(data); toast("Configuration IA enregistrée");
  } catch (err) { toast(err.message); }
});
$("#llm-refresh").addEventListener("click", refreshLlmStatus);
$("#btn-scan").addEventListener("click", async () => { try { STATE = await api("/api/scan", { method: "POST" }); render(); toast("Scan terminé"); } catch (err) { toast(err.message); } });
$("#btn-add").addEventListener("click", () => openEditModal(null));
$("#root-form")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try { await api("/api/discovery/roots", { method: "POST", body: JSON.stringify({ path: $("#root-path").value }) }); $("#root-path").value = ""; refreshRoots(); toast("Dossier ajouté"); }
  catch (err) { toast(err.message); }
});
$("#token-form")?.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const scope = $("#token-scope").value;
    const data = await api("/api/tokens", { method: "POST", body: JSON.stringify({ name: $("#token-name").value, scopes: scope === "write" ? ["read", "write"] : ["read"] }) });
    $("#token-result").textContent = data.token;
    toast("Jeton créé — copiez-le maintenant");
  } catch (err) { toast(err.message); }
});
refresh();
setInterval(refresh, 5000);
