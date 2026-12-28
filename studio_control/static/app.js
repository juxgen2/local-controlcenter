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
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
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
  const bytes = fmtBytes(live.rss);
  return `<div class="ram-readout"><span class="ram-percent">${label}</span><span class="muted">${bytes}</span></div>
    <div class="ram-gauge" role="img" aria-label="${esc(label)} de RAM utilisée" title="${esc(bytes)} · ${esc(label)}"><span style="width:${width.toFixed(2)}%"></span></div>`;
}
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden"); clearTimeout(toast._h); toast._h = setTimeout(() => t.classList.add("hidden"), 3500); }
function techIcon(tech) { return { Python: "🐍", "Node.js": "🟢", Java: "☕", Docker: "🐳", Ruby: "💎", Go: "🔵", PHP: "🐘", PostgreSQL: "🐘", MySQL: "🐬", Redis: "🔴", Nginx: "🌐" }[tech] || "⚙️"; }
async function api(path, opts = {}) { const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts }); const data = await r.json().catch(() => ({})); if (!r.ok) throw new Error(data.error || r.statusText); return data; }
function statusBadge(s) { return `<span class="status ${s}">${s}</span>`; }

async function refresh() {
  try { STATE = await api("/api/state"); render(); } catch (e) { toast("Échec du scan : " + e.message); }
}
function render() {
  if (!STATE) return;
  const d = STATE.docker;
  const badge = $("#docker-badge");
  badge.textContent = d.available ? `Docker ${d.version || ""}` : "Docker indisponible";
  badge.className = "badge " + (d.available ? "ok" : "bad");
  renderOverview(); renderServices(); renderPorts(); renderDocker();
}
function renderOverview() {
  const s = STATE.stats || {}, c = STATE.counts;
  const dockerOk = STATE.docker.available;
  $("#stat-cards").innerHTML = [
    ["Services actifs", c.active, "en cours d'exécution"],
    ["Services arrêtés", c.stopped, "dans le registre"],
    ["Ports occupés", c.ports, "ports TCP en écoute"],
    ["CPU global", (s.cpu_percent ?? "—") + " %", ""],
    ["RAM", fmtBytes(s.memory_used), "sur " + fmtBytes(s.memory_total) + " · " + (s.memory_percent ?? "—") + " %"],
    ["Docker", dockerOk ? "Connecté" : "Arrêté", dockerOk ? `${STATE.docker.containers.length} conteneur(s)` : (STATE.docker.error || "")],
  ].map(([l, v, sub]) => `<div class="card"><div class="label">${esc(l)}</div><div class="value">${esc(v)}</div><div class="sub">${esc(sub)}</div></div>`).join("");
  const running = STATE.services.filter((v) => v.status === "running");
  $("#overview-services").innerHTML = running.length ? servicesTable(running) : '<div class="empty">Aucun service actif.</div>';
  const sys = $("#system-services");
  sys.innerHTML = $("#show-system").checked
    ? `<table><thead><tr><th>Processus</th><th>PID</th><th>Ports</th><th>CPU</th><th>RAM</th></tr></thead><tbody>${
        STATE.system_services.map((s) => `<tr><td>${techIcon(s.technology)} ${esc(s.name)}</td><td>${s.pid}</td><td>${esc(s.ports.join(", "))}</td><td>${s.cpu} %</td><td>${ramCell(s)}</td></tr>`).join("")
      }</tbody></table>`
    : '<div class="empty">Services système masqués. Cochez « Afficher » pour les voir.</div>';
}
function actionButtons(v) {
  const running = v.status === "running";
  const button = (act, icon, label, { danger = false, ghost = false, disabled = false } = {}) => `<button class="btn sm icon${danger ? " danger" : ""}${ghost ? " ghost" : ""}" data-act="${act}" data-id="${v.id}" title="${label} — ${esc(v.name)}" aria-label="${label} — ${esc(v.name)}" ${disabled ? "disabled" : ""}><span aria-hidden="true">${icon}</span></button>`;
  return `<div class="actions">
    ${v.url || v.live?.url ? button("open", "↗", "Ouvrir") : ""}
    ${button("start", "▶", "Démarrer", { disabled: running })}
    ${button("stop", "■", "Arrêter", { danger: true, disabled: !running })}
    ${button("restart", "↻", "Redémarrer")}
    ${button("detail", "⋯", "Détail", { ghost: true })}
  </div>`;
}
function sortableHeader(key, label) {
  const active = sortKey === key;
  const arrow = active ? (sortDir === 1 ? "▲" : "▼") : "↕";
  const ariaSort = active ? (sortDir === 1 ? "ascending" : "descending") : "none";
  return `<th data-sort="${key}" class="sortable${active ? " sorted" : ""}" aria-sort="${ariaSort}" tabindex="0" title="Trier par ${label}">${label}<span class="sort-arrow" aria-hidden="true">${arrow}</span></th>`;
}
function sortServiceList(list) {
  const keyFn = {
    name: (v) => v.name.toLowerCase(), type: (v) => v.type,
    ports: (v) => ([...servicePorts(v)].sort((a, b) => a - b)[0] ?? null),
    status: (v) => v.status, cpu: (v) => v.live?.cpu ?? null,
    rss: (v) => v.live?.rss ?? null, uptime: (v) => v.live?.uptime ?? null,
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
    ${sortableHeader("name", "Service")}${sortableHeader("type", "Type")}${sortableHeader("ports", "Port")}
    ${sortableHeader("status", "Statut")}${sortableHeader("cpu", "CPU")}${sortableHeader("rss", "RAM")}
    ${sortableHeader("uptime", "Uptime")}<th>Actions</th></tr></thead><tbody>${
    list.map((v) => {
      const live = v.live || {};
      return `<tr class="clickable" data-row="${v.id}">
        <td><button class="copy-btn" data-fav="${v.id}" title="Favori">${v.favorite ? "★" : "☆"}</button> ${techIcon(live.technology || "")} ${esc(v.name)}<div class="muted mono">${esc(v.cwd || "")}</div></td>
        <td>${esc(live.technology || v.type)}</td>
        <td>${esc(servicePorts(v).join(", ") || "—")}</td>
        <td>${statusBadge(v.status)}</td>
        <td>${live.cpu ?? "—"} %</td><td>${ramCell(live)}</td><td>${fmtUptime(live.uptime)}</td>
        <td>${actionButtons(v)}</td></tr>`;
    }).join("")}</tbody></table>`;
}
function renderServices() {
  const q = ($("#search").value || "").toLowerCase();
  const tech = $("#filter-tech").value;
  const status = $("#filter-status").value;
  const favOnly = $("#filter-favorites").checked;
  let list = STATE.services.filter((v) => {
    const hay = `${v.name} ${v.cwd} ${v.type} ${v.live?.technology || ""} ${(v.tags || []).join(" ")}`.toLowerCase();
    if (q && !hay.includes(q)) return false;
    if (tech && (v.live?.technology || v.type) !== tech) return false;
    if (status && v.status !== status) return false;
    if (favOnly && !v.favorite) return false;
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
    $("#docker-view").innerHTML = `<div class="empty">Docker indisponible — ${esc(d.error || "daemon arrêté")}.<br>Studio Control continue de fonctionner.</div>`;
    return;
  }
  const projHtml = (d.projects || []).map((p) => `<div class="project"><h3>📦 ${esc(p.name)}</h3>
    <div class="muted mono">${esc(p.working_dir || "")}${p.config_files?.length ? " · " + esc(p.config_files.join(", ")) : ""}</div>
    <div class="actions" style="margin-top:8px">
      <button class="btn sm" data-compose-act="up" data-project="${esc(p.name)}">Up</button>
      <button class="btn sm danger" data-compose-act="down" data-project="${esc(p.name)}">Down</button>
      <button class="btn sm" data-compose-act="restart" data-project="${esc(p.name)}">Restart</button>
    </div></div>`).join("");
  const rows = (d.containers || []).map((c) => `<tr>
    <td>${esc(c.name)}${c.project ? `<div class="muted">${esc(c.project)}</div>` : ""}</td>
    <td class="mono">${esc(c.image)}</td><td>${esc(c.ports.join(", ") || "—")}</td>
    <td>${statusBadge(c.running ? "running" : "stopped")}</td><td class="muted">${esc(c.status)}</td>
    <td><div class="actions">
      <button class="btn sm" data-docker-act="start" data-name="${esc(c.name)}" ${c.running ? "disabled" : ""}>Start</button>
      <button class="btn sm danger" data-docker-act="stop" data-name="${esc(c.name)}" ${c.running ? "" : "disabled"}>Stop</button>
      <button class="btn sm" data-docker-act="restart" data-name="${esc(c.name)}">Restart</button>
      <button class="btn sm ghost" data-docker-act="logs" data-name="${esc(c.name)}">Logs</button>
    </div></td></tr>`).join("");
  $("#docker-view").innerHTML = `${projHtml}
    <table><thead><tr><th>Conteneur</th><th>Image</th><th>Ports</th><th>Statut</th><th>Détail</th><th>Actions</th></tr></thead>
    <tbody>${rows || '<tr><td colspan="6" class="muted">Aucun conteneur.</td></tr>'}</tbody></table>`;
}
function renderLlmStatus(data) {
  $("#llm-address").value = data.address;
  const status = $("#llm-status");
  status.className = `api-status ${data.available ? "available" : "unavailable"}`;
  status.title = data.available ? "API LLM disponible" : data.error || "API LLM indisponible";
  status.querySelector(".api-status-label").textContent = data.available ? "API disponible" : "API indisponible";
  const extraModels = data.models?.length > 1 ? ` (+${data.models.length - 1} autre${data.models.length > 2 ? "s" : ""})` : "";
  $("#llm-model").textContent = (data.model || (data.available ? "Aucun modèle chargé" : "—")) + extraModels;
  $("#llm-error").textContent = data.error || "";
}
async function refreshLlmStatus() {
  try {
    renderLlmStatus(await api("/api/llm/status"));
  } catch (e) {
    const status = $("#llm-status");
    status.className = "api-status unavailable";
    status.title = e.message;
    status.querySelector(".api-status-label").textContent = "API indisponible";
    $("#llm-error").textContent = e.message;
  }
}
function openDetail(id) {
  const v = STATE.services.find((s) => s.id === Number(id));
  if (!v) return;
  const live = v.live || {};
  const drawer = $("#drawer");
  drawer.innerHTML = `<button class="btn ghost" onclick="document.getElementById('drawer').classList.add('hidden')">✕ Fermer</button>
    <h3>${v.favorite ? "★ " : ""}${esc(v.name)}</h3>
    <dl class="kv">
      <dt>Type</dt><dd>${esc(live.technology || v.type)}</dd>
      <dt>Statut</dt><dd>${statusBadge(v.status)}</dd>
      <dt>PID</dt><dd>${live.pid ?? "—"}</dd>
      <dt>Ports</dt><dd>${esc((v.observed_ports || v.ports || []).join(", ") || "—")}</dd>
      <dt>Répertoire</dt><dd class="mono">${esc(v.cwd || "—")} ${v.cwd ? `<button class="copy-btn" data-copy="${esc(v.cwd)}">📋 Copier</button>` : ""}</dd>
      <dt>Commande</dt><dd class="mono">${esc(v.command_display || v.last_seen_command || "—")} ${v.last_seen_command ? `<button class="copy-btn" data-copy="${esc(v.last_seen_command)}">📋 Copier</button>` : ""}</dd>
      <dt>Commande de démarrage</dt><dd class="mono">${esc(v.start_command || "—")} ${v.start_command_validated ? "✅ validée" : v.start_command ? "⚠️ non validée" : ""}</dd>
      <dt>URL</dt><dd>${v.url || live.url ? `<a href="${esc(v.url || live.url)}" target="_blank" rel="noopener">${esc(v.url || live.url)}</a>` : "—"}</dd>
      <dt>Dernière détection</dt><dd>${v.last_detected ? new Date(v.last_detected * 1000).toLocaleString() : "—"}</dd>
    </dl>
    <div class="actions">
      ${v.url || live.url ? `<button class="btn" data-act="open" data-id="${v.id}">Open</button>` : ""}
      <button class="btn" data-act="edit" data-id="${v.id}">✏️ Modifier</button>
      <button class="btn" data-act="logs" data-id="${v.id}">📄 Logs</button>
      <button class="btn danger" data-act="delete" data-id="${v.id}">🗑 Retirer</button>
    </div>
    <div id="detail-logs" style="margin-top:14px"></div>`;
  drawer.classList.remove("hidden");
}
function openLogs(id) {
  const el = $("#detail-logs");
  if (!el) return;
  el.innerHTML = '<div class="muted">Chargement des logs…</div>';
  api(`/api/services/${id}/logs`).then((r) => {
    el.innerHTML = (r.note ? `<div class="muted">${esc(r.note)}</div>` : "")
      + (r.logs ? `<pre class="logs">${esc(r.logs)}</pre>` : (r.error ? `<div class="empty">${esc(r.error)}</div>` : '<div class="empty">Aucun log.</div>'));
  }).catch((e) => { el.innerHTML = `<div class="empty">${esc(e.message)}</div>`; });
}
function openEditModal(v) {
  const m = $("#modal");
  m.innerHTML = `<div class="modal" role="dialog">
    <h3>${v ? "Modifier" : "Ajouter"} un service</h3>
    <label>Nom *</label><input id="f-name" value="${esc(v?.name || "")}">
    <label>Description</label><input id="f-description" value="${esc(v?.description || "")}">
    <label>Type</label><select id="f-type">
      ${["native", "docker", "compose"].map((t) => `<option ${v?.type === t ? "selected" : ""}>${t}</option>`).join("")}
    </select>
    <label>Répertoire de lancement</label><input id="f-cwd" class="mono" value="${esc(v?.cwd || "")}">
    <label>Commande de démarrage</label><input id="f-start" class="mono" value="${esc(v?.start_command || "")}">
    <label><input type="checkbox" id="f-validated" ${v?.start_command_validated ? "checked" : ""}> Commande validée (autorise Start)</label>
    <label>Virtualenv (optionnel)</label><input id="f-venv" class="mono" value="${esc(v?.virtualenv || "")}">
    <label>Ports attendus (séparés par des virgules)</label><input id="f-ports" class="mono" value="${esc((v?.ports || []).join(", "))}">
    <label>URL</label><input id="f-url" value="${esc(v?.url || "")}">
    <label>Catégorie</label><input id="f-category" value="${esc(v?.category || "")}">
    <label>Tags (séparés par des virgules)</label><input id="f-tags" value="${esc((v?.tags || []).join(", "))}">
    <label><input type="checkbox" id="f-favorite" ${v?.favorite ? "checked" : ""}> Favori</label>
    <div class="row">
      <button class="btn ghost" id="m-cancel">Annuler</button>
      <button class="btn primary" id="m-save">${v ? "Enregistrer" : "Ajouter"}</button>
    </div></div>`;
  m.classList.remove("hidden");
  const payload = () => ({
    name: $("#f-name").value.trim(), description: $("#f-description").value, type: $("#f-type").value,
    cwd: $("#f-cwd").value, start_command: $("#f-start").value, start_command_validated: $("#f-validated").checked,
    virtualenv: $("#f-venv").value, ports: $("#f-ports").value, url: $("#f-url").value,
    category: $("#f-category").value, tags: $("#f-tags").value.split(",").map((s) => s.trim()).filter(Boolean),
    favorite: $("#f-favorite").checked,
  });
  $("#m-cancel").onclick = () => m.classList.add("hidden");
  $("#m-save").onclick = async () => {
    try {
      if (v) await api(`/api/services/${v.id}`, { method: "PATCH", body: JSON.stringify(payload()) });
      else await api("/api/services", { method: "POST", body: JSON.stringify(payload()) });
      m.classList.add("hidden"); toast("Service enregistré"); refresh();
    } catch (e) { toast(e.message); }
  };
}
document.addEventListener("click", (e) => {
  const tab = e.target.closest("[data-tab]");
  if (tab) { currentTab = tab.dataset.tab; document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b === tab)); document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === "tab-" + currentTab)); if (currentTab === "ai") refreshLlmStatus(); return; }
  const sortTh = e.target.closest("th[data-sort]");
  if (sortTh) { const k = sortTh.dataset.sort; sortDir = sortKey === k ? -sortDir : 1; sortKey = k; render(); return; }
  const fav = e.target.closest("[data-fav]");
  if (fav) {
    const v = STATE.services.find((s) => s.id === Number(fav.dataset.fav));
    api(`/api/services/${fav.dataset.fav}`, { method: "PATCH", body: JSON.stringify({ favorite: !(v?.favorite) }) })
      .then(() => refresh()).catch((err) => toast(err.message));
    return;
  }
  const copy = e.target.closest("[data-copy]");
  if (copy) { navigator.clipboard.writeText(copy.dataset.copy); toast("Copié"); return; }
  const cAct = e.target.closest("[data-compose-act]");
  if (cAct) {
    const action = cAct.dataset.composeAct, project = cAct.dataset.project;
    if (action === "down" && !confirm(`Arrêter le projet Compose ${project} ?`)) return;
    api(`/api/docker/projects/${encodeURIComponent(project)}/${action}`, { method: "POST", body: "{}" })
      .then(() => { toast(`${action} ${project}`); refresh(); }).catch((err) => toast(err.message));
    return;
  }
  const dAct = e.target.closest("[data-docker-act]");
  if (dAct) {
    const name = dAct.dataset.name, action = dAct.dataset.dockerAct;
    if (action === "logs") {
      api(`/api/docker/containers/${encodeURIComponent(name)}/logs`).then((r) => {
        $("#modal").innerHTML = `<div class="modal"><h3>Logs — ${esc(name)}</h3><pre class="logs">${esc(r.logs || r.error || "Aucun log.")}</pre><div class="row"><button class="btn" onclick="document.getElementById('modal').classList.add('hidden')">Fermer</button></div></div>`;
        $("#modal").classList.remove("hidden");
      }).catch((err) => toast(err.message));
      return;
    }
    if (action === "stop" && !confirm(`Arrêter le conteneur ${name} ?`)) return;
    api(`/api/docker/containers/${encodeURIComponent(name)}/${action}`, { method: "POST", body: "{}" })
      .then(() => { toast(`${action} ${name}`); refresh(); }).catch((err) => toast(err.message));
    return;
  }
  const act = e.target.closest("[data-act]");
  if (act) {
    const v = STATE.services.find((s) => s.id === Number(act.dataset.id));
    if (act.dataset.act === "open") { const url = v?.url || v?.live?.url; if (url) window.open(url, "_blank", "noopener"); return; }
    if (act.dataset.act === "detail") { openDetail(act.dataset.id); return; }
    if (act.dataset.act === "edit") { openEditModal(v); return; }
    if (act.dataset.act === "logs") { openLogs(act.dataset.id); return; }
    if (act.dataset.act === "delete") {
      if (!confirm(`Retirer « ${v.name} » du registre ? Le processus ne sera pas arrêté.`)) return;
      api(`/api/services/${v.id}`, { method: "DELETE" }).then(() => { $("#drawer").classList.add("hidden"); toast("Service retiré"); refresh(); }).catch((err) => toast(err.message));
      return;
    }
    if (["start", "stop", "restart"].includes(act.dataset.act)) {
      const confirmNeeded = act.dataset.act === "stop" && v && !v.start_command_validated;
      if (confirmNeeded && !confirm(`Arrêter « ${v.name} » ? Le processus a été détecté automatiquement et sa commande n'est pas validée.`)) return;
      api(`/api/services/${v.id}/${act.dataset.act}`, { method: "POST", body: JSON.stringify({ confirm: confirmNeeded }) })
        .then((r) => { toast(`${act.dataset.act} : ${r.ok ? "OK" : "erreur"}`); refresh(); })
        .catch((err) => toast(err.message));
      return;
    }
  }
  const row = e.target.closest("[data-row]");
  if (row && !e.target.closest("button")) openDetail(row.dataset.row);
});
document.addEventListener("keydown", (e) => {
  const header = e.target.closest?.("th[data-sort]");
  if (header && (e.key === "Enter" || e.key === " ")) {
    e.preventDefault();
    header.click();
  }
});
["search", "port-search"].forEach((id) => $("#" + id)?.addEventListener("input", () => { if (id === "search") renderServices(); else renderPorts(); }));
$("#filter-tech").addEventListener("change", renderServices);
$("#filter-status").addEventListener("change", renderServices);
$("#filter-favorites").addEventListener("change", renderServices);
$("#show-system").addEventListener("change", renderOverview);
$("#llm-settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const save = $("#llm-save");
  save.disabled = true;
  try {
    const data = await api("/api/llm/settings", { method: "PATCH", body: JSON.stringify({ address: $("#llm-address").value }) });
    renderLlmStatus(data);
    toast(data.available ? "Adresse enregistrée · API disponible" : "Adresse enregistrée · API indisponible");
  } catch (err) { toast(err.message); }
  finally { save.disabled = false; }
});
$("#llm-refresh").addEventListener("click", refreshLlmStatus);
$("#btn-scan").addEventListener("click", async () => { try { STATE = await api("/api/scan", { method: "POST" }); render(); toast("Scan terminé"); } catch (err) { toast(err.message); } });
$("#btn-add").addEventListener("click", () => openEditModal(null));
refresh();
setInterval(refresh, 5000);