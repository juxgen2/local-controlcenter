"use strict";
let STATE = null;
let currentTab = "overview";
let sortKey = "name", sortDir = 1;
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtBytes = (b) => b == null ? "—" : b < 1024 ? b + " B" : b < 1048576 ? (b / 1024).toFixed(0) + " Mo" : (b / 1048576).toFixed(1) + " Go";
const fmtUptime = (s) => s == null ? "—" : s < 60 ? s + "s" : s < 3600 ? Math.floor(s / 60) + "m " + (s % 60) + "s" : s < 86400 ? Math.floor(s / 3600) + "h " + Math.floor((s % 3600) / 60) + "m" : Math.floor(s / 86400) + "j " + Math.floor((s % 86400) / 3600) + "h";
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
        STATE.system_services.map((s) => `<tr><td>${techIcon(s.technology)} ${esc(s.name)}</td><td>${s.pid}</td><td>${esc(s.ports.join(", "))}</td><td>${s.cpu} %</td><td>${fmtBytes(s.rss)}</td></tr>`).join("")
      }</tbody></table>`
    : '<div class="empty">Services système masqués. Cochez « Afficher » pour les voir.</div>';
}
function actionButtons(v) {
  const running = v.status === "running";
  return `<div class="actions">
    ${v.url || v.live?.url ? `<button class="btn sm" data-act="open" data-id="${v.id}">Open</button>` : ""}
    <button class="btn sm" data-act="start" data-id="${v.id}" ${running ? "disabled" : ""}>Start</button>
    <button class="btn sm danger" data-act="stop" data-id="${v.id}" ${running ? "" : "disabled"}>Stop</button>
    <button class="btn sm" data-act="restart" data-id="${v.id}">Restart</button>
    <button class="btn sm ghost" data-act="detail" data-id="${v.id}">Détail</button>
  </div>`;
}
function servicesTable(list) {
  if (!list.length) return '<div class="empty">Aucun service.</div>';
  return `<table><thead><tr>
    <th data-sort="name">Service</th><th data-sort="type">Type</th><th data-sort="ports">Ports</th>
    <th data-sort="status">Statut</th><th data-sort="cpu">CPU</th><th data-sort="rss">RAM</th>
    <th data-sort="uptime">Uptime</th><th>Actions</th></tr></thead><tbody>${
    list.map((v) => {
      const live = v.live || {};
      return `<tr class="clickable" data-row="${v.id}">
        <td>${v.favorite ? "★ " : ""}${techIcon(live.technology || "")} ${esc(v.name)}<div class="muted mono">${esc(v.cwd || "")}</div></td>
        <td>${esc(live.technology || v.type)}</td>
        <td>${esc((v.observed_ports || v.ports || []).join(", ") || "—")}</td>
        <td>${statusBadge(v.status)}</td>
        <td>${live.cpu ?? "—"} %</td><td>${fmtBytes(live.rss)}</td><td>${fmtUptime(live.uptime)}</td>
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
  const keyFn = { name: (v) => v.name.toLowerCase(), type: (v) => v.type, ports: (v) => (v.observed_ports || v.ports || [])[0] ?? 0,
    status: (v) => v.status, cpu: (v) => v.live?.cpu ?? 0, rss: (v) => v.live?.rss ?? 0, uptime: (v) => v.live?.uptime ?? 0 };
  list.sort((a, b) => { const k = keyFn[sortKey]; const va = k(a), vb = k(b); return (va < vb ? -1 : va > vb ? 1 : 0) * sortDir; });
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
    <div class="muted mono">${esc(p.working_dir || "")}${p.config_files?.length ? " · " + esc(p.config_files.join(", ")) : ""}</div></div>`).join("");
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
    </div>
    <div id="detail-logs" style="margin-top:14px"></div>`;
  drawer.classList.remove("hidden");
}
document.addEventListener("click", (e) => {
  const tab = e.target.closest("[data-tab]");
  if (tab) { currentTab = tab.dataset.tab; document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b === tab)); document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === "tab-" + currentTab)); return; }
  const sortTh = e.target.closest("th[data-sort]");
  if (sortTh) { const k = sortTh.dataset.sort; sortDir = sortKey === k ? -sortDir : 1; sortKey = k; renderServices(); return; }
  const copy = e.target.closest("[data-copy]");
  if (copy) { navigator.clipboard.writeText(copy.dataset.copy); toast("Copié"); return; }
  const dAct = e.target.closest("[data-docker-act]");
  if (dAct) { toast("Contrôle Docker disponible au Lot 2"); return; }
  const act = e.target.closest("[data-act]");
  if (act) {
    const v = STATE.services.find((s) => s.id === Number(act.dataset.id));
    if (act.dataset.act === "open") { const url = v?.url || v?.live?.url; if (url) window.open(url, "_blank", "noopener"); return; }
    if (act.dataset.act === "detail") { openDetail(act.dataset.id); return; }
    if (act.dataset.act === "logs") { $("#detail-logs").innerHTML = '<div class="empty">Logs disponibles au Lot 2.</div>'; return; }
    toast("Contrôle disponible au Lot 2"); return;
  }
  const row = e.target.closest("[data-row]");
  if (row && !e.target.closest("button")) openDetail(row.dataset.row);
});
["search", "port-search"].forEach((id) => $("#" + id)?.addEventListener("input", () => { if (id === "search") renderServices(); else renderPorts(); }));
$("#filter-tech").addEventListener("change", renderServices);
$("#filter-status").addEventListener("change", renderServices);
$("#filter-favorites").addEventListener("change", renderServices);
$("#show-system").addEventListener("change", renderOverview);
$("#btn-scan").addEventListener("click", async () => { try { STATE = await api("/api/scan", { method: "POST" }); render(); toast("Scan terminé"); } catch (err) { toast(err.message); } });
$("#btn-add").addEventListener("click", () => toast("Ajout manuel disponible au Lot 2"));
refresh();
setInterval(refresh, 5000);