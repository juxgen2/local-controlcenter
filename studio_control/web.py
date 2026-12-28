"""Application FastAPI : pages, API V1 historique et API V2."""

from __future__ import annotations

import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

import psutil
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import docker as docker_mod
from . import llm as llm_mod
from . import scanner
from .ai_analyze import analyze_project
from .auth import actor_from_request, create_agent_token, create_session, ensure_admin_secret, verify_admin_secret
from .config import LOOPBACK_HOSTS, Settings
from .controller import ActionError, Controller
from .db import Registry
from .diagnostics import diagnose_service
from .discovery import reconcile, register_disk_projects, scan_configured_roots
from .health import refresh_health
from .identity import discovered_key, display_command
from .autorestart import AutoRestartWorker
from .jobs import JobWorker
from .mcp_server import list_tools, resolve_service
from .permissions import PermissionDenied, authorize
from .redact import redact

BASE_DIR = Path(__file__).resolve().parent
SESSION_COOKIE = "sc_session"


class LiveState:
    def __init__(self, registry: Registry):
        self.registry = registry
        self.lock = threading.Lock()
        self.services: list[dict] = []
        self.stats: dict = {}
        self.docker: dict = {"available": False, "containers": [], "projects": []}
        self.scanned_at: float | None = None
        self.last_error: str = ""
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._scanning = False

    def refresh(self) -> None:
        with self.lock:
            if self._scanning:
                return
            self._scanning = True
        try:
            services = scanner.scan_listening()
            stats = scanner.scan_system_stats()
            docker = docker_mod.list_containers()
            with self.lock:
                self.services = services
                self.stats = stats
                self.docker = docker
                self.scanned_at = time.time()
                self.last_error = ""
                self._auto_register()
                reconcile(self.registry)
        except Exception as exc:
            with self.lock:
                self.last_error = str(exc)
        finally:
            with self.lock:
                self._scanning = False

    def _auto_register(self) -> None:
        for svc in self.services:
            if svc["is_system"] or svc["is_docker_proxy"]:
                continue
            self.registry.upsert_discovered({
                "key": discovered_key(svc["cwd"], svc["cmdline"]),
                "name": svc["name"],
                "type": "native",
                "cwd": svc["cwd"] or "",
                "last_seen_command": svc["command"],
                "observed_ports": svc["ports"],
                "url": svc["url"],
                "discovered": True,
                "identity_fingerprint": svc.get("fingerprint") or "",
                "last_pid": svc.get("pid"),
                "last_create_time": svc.get("create_time"),
                "kind": svc.get("kind") or "service",
                "management_level": "read_only",
                "agent_policy": "deny",
            })
        for c in self.docker.get("containers", []):
            self.registry.upsert_discovered({
                "key": f"docker:{c['name']}",
                "name": c["name"],
                "type": "docker",
                "cwd": c["compose_working_dir"],
                "last_seen_command": f"docker run {c['image']}",
                "observed_ports": c["ports"],
                "url": f"http://127.0.0.1:{c['ports'][0]}" if c["ports"] else "",
                "discovered": True,
                "kind": "service",
            })
        for p in self.docker.get("projects", []):
            self.registry.upsert_discovered({
                "key": f"compose:{p['name']}",
                "name": p["name"],
                "type": "compose",
                "cwd": p["working_dir"],
                "last_seen_command": "docker compose up -d",
                "observed_ports": [],
                "discovered": True,
                "kind": "service",
            })

    def start_background(self, interval: float) -> None:
        if self._thread and self._thread.is_alive():
            return

        def loop():
            while not self._stop.wait(interval):
                self.refresh()

        self._thread = threading.Thread(target=loop, daemon=True, name="scan-loop")
        self._thread.start()

    def stop_background(self) -> None:
        self._stop.set()


def _live_for(row: dict, live: LiveState) -> dict | None:
    if row["type"] == "native":
        for svc in live.services:
            if discovered_key(svc["cwd"], svc["cmdline"]) == row["key"] or (
                row.get("identity_fingerprint") and svc.get("fingerprint") == row.get("identity_fingerprint")
            ):
                return svc
        return None
    if row["type"] == "docker":
        for c in live.docker.get("containers", []):
            keys = {f"docker:{c['name']}", f"docker:{c.get('project') or ''}:{c['name']}"}
            if row["key"] in keys:
                return c
        return None
    if row["type"] == "compose":
        for p in live.docker.get("projects", []):
            if f"compose:{p['name']}" == row["key"]:
                return p
        return None
    return None


def _status(row: dict, info: dict | None, live: LiveState) -> str:
    if info is None:
        return "stopped"
    if row["type"] == "docker":
        return "running" if info.get("running") else "stopped"
    if row["type"] == "compose":
        names = set(info.get("containers", []))
        return "running" if any(c["name"] in names and c.get("running") for c in live.docker.get("containers", [])) else "stopped"
    return "running" if info.get("pid") and psutil.pid_exists(info["pid"]) else "stopped"


def build_service_views(registry: Registry, live: LiveState, controller: Controller | None = None) -> list[dict]:
    views = []
    projects = {p["id"]: p for p in registry.list_projects()}
    for row in registry.list_all():
        info = _live_for(row, live)
        view = dict(row)
        view["live"] = info
        view["status"] = controller.status_for(row, info) if controller else _status(row, info, live)
        view["command_display"] = redact(row.get("last_seen_command") or "")
        view["start_command_display"] = redact(row.get("start_command") or "")
        project = projects.get(row.get("project_id"))
        view["project_name"] = project["name"] if project else ""
        view["project_slug"] = project["slug"] if project else ""
        if not view.get("short_description") and project:
            view["short_description"] = project.get("short_description") or ""
        views.append(view)
    return views


def build_project_views(registry: Registry, services: list[dict]) -> list[dict]:
    grouped: dict[int, list[dict]] = {}
    for svc in services:
        if svc.get("project_id"):
            grouped.setdefault(svc["project_id"], []).append(svc)
    views = []
    for project in registry.list_projects():
        members = grouped.get(project["id"], [])
        running = sum(1 for s in members if s.get("status") == "running")
        views.append({
            **project,
            "services": members,
            "service_count": len(members),
            "running_count": running,
            "status": "running" if running else ("stopped" if members else "unknown"),
        })
    return views


def build_state(registry: Registry, live: LiveState, controller: Controller | None = None) -> dict:
    services = build_service_views(registry, live, controller)
    system = [s for s in live.services if s["is_system"]]
    ports = [
        {"address": p["address"], "port": p["port"], "pid": s["pid"], "process": s["name"],
         "technology": s["technology"], "system": s["is_system"]}
        for s in live.services for p in s["sockets"]
    ]
    ports.sort(key=lambda p: p["port"])
    running = sum(1 for v in services if v["status"] == "running")
    projects = build_project_views(registry, services)
    return {
        "scanned_at": live.scanned_at,
        "scan_error": live.last_error,
        "stats": live.stats,
        "docker": live.docker,
        "services": services,
        "projects": projects,
        "system_services": system,
        "ports": ports,
        "jobs": registry.list_jobs(20),
        "counts": {
            "active": running,
            "stopped": len(services) - running,
            "ports": len({p["port"] for p in ports}),
            "system": len(system),
            "projects": len(projects),
        },
    }


def create_app(settings: Settings | None = None, registry: Registry | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.ensure_dirs()
    registry = registry or Registry(settings.db_path, settings.backups_dir)
    live = LiveState(registry)
    controller = Controller(settings, registry, live)
    ensure_admin_secret(settings.admin_secret_path)

    def _analyze_job(payload: dict) -> None:
        address = registry.get_setting("llm_address", settings.llm_address)
        model = registry.get_setting("llm_model")
        analyze_project(registry, int(payload["project_id"]), address, model)

    def _disk_job(payload: dict) -> None:
        register_disk_projects(registry, scan_configured_roots(registry))
        reconcile(registry)

    worker = JobWorker(registry, {"analyze_project": _analyze_job, "disk_scan": _disk_job})
    recovery = AutoRestartWorker(registry, controller)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        live.refresh()
        live.start_background(settings.scan_interval)
        worker.start()
        recovery.start()
        if registry.list_roots():
            registry.enqueue_job("disk_scan", {})
        yield
        recovery.stop()
        worker.stop()
        live.stop_background()

    app = FastAPI(title="Studio Control", lifespan=lifespan)
    app.state.settings = settings
    app.state.registry = registry
    app.state.live = live
    app.state.controller = controller

    @app.middleware("http")
    async def guard_origin(request: Request, call_next):
        host = (request.headers.get("host") or "").split(":")[0]
        if host and host not in LOOPBACK_HOSTS and host != "testserver":
            return JSONResponse({"error": "Hôte refusé", "code": "host_denied"}, status_code=403)
        if request.method in ("POST", "PATCH", "DELETE", "PUT"):
            origin = request.headers.get("origin") or request.headers.get("referer", "")
            auth = request.headers.get("authorization", "")
            if origin:
                parsed = urlparse(origin).hostname
                if parsed not in LOOPBACK_HOSTS:
                    return JSONResponse({"error": "Origine refusée", "code": "origin_denied"}, status_code=403)
            elif not auth.lower().startswith("bearer ") and request.url.path.startswith("/api/v1/"):
                return JSONResponse({"error": "Origine ou token requis", "code": "csrf"}, status_code=403)
        return await call_next(request)

    templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

    def actor_of(request: Request) -> dict:
        return actor_from_request(registry, request.headers.get("authorization"), request.cookies.get(SESSION_COOKIE))

    def require(request: Request, action: str, service: dict | None = None) -> dict:
        actor = actor_of(request)
        # UI locale historique : sans token, l'humain local reste autorisé en V2.
        if actor["kind"] == "anonymous" and not request.url.path.startswith("/api/v1/") and not request.url.path.startswith("/mcp"):
            actor = {"kind": "human", "name": "local-ui", "scopes": ["admin"]}
        try:
            authorize(actor, action, service)
        except PermissionDenied as exc:
            raise ActionError(str(exc), exc.status) from exc
        return actor

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        return templates.TemplateResponse(request, "index.html")

    @app.get("/api/health")
    def health():
        from . import __version__
        return {"ok": True, "version": __version__, "docker": live.docker.get("available", False), "schema": registry.schema_version()}

    @app.get("/api/state")
    def state():
        payload = build_state(registry, live, controller)
        try:
            refresh_health(registry, payload["services"])
        except Exception:
            pass
        return payload

    @app.get("/api/llm/status")
    def llm_status():
        address = registry.get_setting("llm_address", settings.llm_address)
        return llm_mod.status(address)

    @app.patch("/api/llm/settings")
    def update_llm_settings(body: dict):
        try:
            address = llm_mod.normalize_address(body.get("address"))
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        registry.set_setting("llm_address", address)
        if "model" in body:
            registry.set_setting("llm_model", str(body.get("model") or ""))
        if body.get("token"):
            registry.set_setting("llm_token", str(body["token"]))
        return llm_mod.status(address)

    @app.post("/api/llm/test")
    def llm_test():
        return llm_status()

    @app.post("/api/scan")
    def scan():
        live.refresh()
        return build_state(registry, live, controller)

    def _parse_ports(value) -> list[int]:
        if isinstance(value, list):
            return [int(p) for p in value if str(p).strip().isdigit()]
        if isinstance(value, str):
            return [int(p) for p in value.replace(" ", "").split(",") if p.isdigit()]
        return []

    @app.post("/api/services", status_code=201)
    def create_service(body: dict):
        if not body.get("name", "").strip():
            return JSONResponse({"error": "Le nom est requis"}, status_code=400)
        row = {
            "key": f"manual:{__import__('uuid').uuid4().hex[:12]}",
            "name": body["name"].strip(),
            "description": body.get("description", ""),
            "type": body.get("type", "native"),
            "cwd": body.get("cwd", ""),
            "start_command": body.get("start_command", ""),
            "start_command_validated": bool(body.get("start_command_validated", False)),
            "virtualenv": body.get("virtualenv", ""),
            "ports": _parse_ports(body.get("ports", [])),
            "url": body.get("url", ""),
            "category": body.get("category", ""),
            "tags": body.get("tags") or [],
            "favorite": bool(body.get("favorite", False)),
            "discovered": False,
            "provenance": "manual",
        }
        return registry.insert(row)

    @app.patch("/api/services/{service_id}")
    def update_service(service_id: int, body: dict):
        current = registry.get(service_id)
        if not current:
            return JSONResponse({"error": "Service introuvable"}, status_code=404)
        fields: dict = {"provenance": "manual"}
        for f in ("name", "description", "short_description", "type", "cwd", "virtualenv", "url", "category",
                  "management_level", "agent_policy"):
            if f in body:
                fields[f] = body[f]
        if "ports" in body:
            fields["ports"] = _parse_ports(body["ports"])
        if "tags" in body:
            fields["tags"] = body["tags"] or []
        if "favorite" in body:
            fields["favorite"] = bool(body["favorite"])
        if "start_command" in body:
            fields["start_command"] = body["start_command"]
            if body["start_command"] != current.get("start_command", "") and "start_command_validated" not in body:
                fields["start_command_validated"] = False
        if "start_command_validated" in body:
            fields["start_command_validated"] = bool(body["start_command_validated"])
        return registry.update(service_id, fields)

    @app.delete("/api/services/{service_id}")
    def delete_service(service_id: int):
        if not registry.delete(service_id):
            return JSONResponse({"error": "Service introuvable"}, status_code=404)
        return {"ok": True}

    def _run_action(request: Request, action_name: str, service_id: int, body: dict | None):
        confirm = bool((body or {}).get("confirm", False))
        row = registry.get(service_id)
        try:
            actor = require(request, action_name, row)
            fn = {"start": controller.start, "stop": controller.stop, "restart": controller.restart}[action_name]
            result = fn(service_id, confirm=confirm, actor=actor)
            registry.add_audit(actor=actor.get("name"), origin="ui", service_id=service_id, action=action_name, result="ok")
            return result
        except ActionError as exc:
            registry.add_audit(actor="local", origin="ui", service_id=service_id, action=action_name, result="denied", error=str(exc))
            return JSONResponse({"error": str(exc)}, status_code=exc.status)

    @app.post("/api/services/{service_id}/start")
    def start_service(service_id: int, request: Request, body: dict | None = None):
        return _run_action(request, "start", service_id, body)

    @app.post("/api/services/{service_id}/stop")
    def stop_service(service_id: int, request: Request, body: dict | None = None):
        return _run_action(request, "stop", service_id, body)

    @app.post("/api/services/{service_id}/restart")
    def restart_service(service_id: int, request: Request, body: dict | None = None):
        return _run_action(request, "restart", service_id, body)

    @app.get("/api/services/{service_id}/logs")
    def service_logs(service_id: int, tail: int = 200):
        try:
            return controller.read_logs(service_id, tail=tail)
        except ActionError as exc:
            return JSONResponse({"error": str(exc)}, status_code=exc.status)

    @app.get("/api/services/{service_id}/diagnose")
    def service_diagnose(service_id: int):
        row = registry.get(service_id)
        if not row:
            return JSONResponse({"error": "Service introuvable"}, status_code=404)
        views = {v["id"]: v for v in build_service_views(registry, live, controller)}
        view = views.get(service_id) or row
        return diagnose_service(view, view.get("live"), bool(live.docker.get("available")))

    @app.post("/api/docker/containers/{name}/{action}")
    def docker_container_action(name: str, action: str, request: Request):
        row = next((s for s in registry.list_all() if s["type"] == "docker" and s["name"] == name), None)
        if row:
            mapped = {"start": "start", "stop": "stop", "restart": "restart"}.get(action)
            if not mapped:
                return JSONResponse({"error": "Action inconnue"}, status_code=400)
            return _run_action(request, mapped, row["id"], {})
        result = docker_mod.container_action(name, action)
        if not result["ok"]:
            return JSONResponse({"error": result["error"]}, status_code=502)
        return result

    @app.get("/api/docker/containers/{name}/logs")
    def docker_container_logs(name: str, tail: int = 200):
        return docker_mod.container_logs(name, tail=tail)

    @app.post("/api/docker/projects/{project}/{action}")
    def docker_project_action(project: str, action: str, request: Request):
        row = registry.get_by_key(f"compose:{project}")
        mapped = {"up": "start", "down": "stop", "restart": "restart"}.get(action)
        if row and mapped:
            return _run_action(request, mapped, row["id"], {})
        info = next((p for p in live.docker.get("projects", []) if p["name"] == project), {})
        result = docker_mod.compose_action(
            project, action, working_dir=info.get("working_dir", ""), config_files=info.get("config_files") or []
        )
        if not result["ok"]:
            return JSONResponse({"error": result["error"]}, status_code=502)
        return result

    @app.get("/api/projects")
    def list_projects():
        state_payload = build_state(registry, live, controller)
        return {"projects": state_payload["projects"]}

    @app.patch("/api/projects/{project_id}")
    def patch_project(project_id: int, body: dict):
        updated = registry.update_project(project_id, body)
        if not updated:
            return JSONResponse({"error": "Projet introuvable"}, status_code=404)
        return updated

    @app.post("/api/projects/{project_id}/analyze")
    def analyze(project_id: int):
        if not registry.get_project(project_id):
            return JSONResponse({"error": "Projet introuvable"}, status_code=404)
        job = registry.enqueue_job("analyze_project", {"project_id": project_id})
        registry.update_project(project_id, {"analysis_status": "queued"})
        return {"ok": True, "job": job}

    @app.get("/api/discovery/roots")
    def get_roots():
        return {"roots": registry.list_roots()}

    @app.post("/api/discovery/roots")
    def add_root(body: dict):
        path = str(body.get("path") or "").strip()
        if not path:
            return JSONResponse({"error": "path requis"}, status_code=400)
        root = registry.upsert_root(path, bool(body.get("enabled", True)), int(body.get("max_depth") or 3), body.get("excludes") or [])
        registry.enqueue_job("disk_scan", {})
        return root

    @app.delete("/api/discovery/roots/{root_id}")
    def remove_root(root_id: int):
        if not registry.delete_root(root_id):
            return JSONResponse({"error": "Racine introuvable"}, status_code=404)
        return {"ok": True}

    @app.post("/api/discovery/scan")
    def discovery_scan():
        live.refresh()
        job = registry.enqueue_job("disk_scan", {})
        return {"ok": True, "job": job, "state": build_state(registry, live, controller)}

    @app.get("/api/audit")
    def audit():
        return {"events": registry.list_audit()}

    @app.post("/api/auth/login")
    def login(body: dict):
        if not verify_admin_secret(settings.admin_secret_path, str(body.get("secret") or "")):
            return JSONResponse({"error": "secret invalide"}, status_code=403)
        session_id = create_session(registry)
        response = JSONResponse({"ok": True})
        response.set_cookie(SESSION_COOKIE, session_id, httponly=True, samesite="strict", max_age=12 * 3600)
        return response

    @app.post("/api/tokens")
    def create_token(body: dict):
        name = str(body.get("name") or "").strip()
        scopes = body.get("scopes") or ["read"]
        if not name:
            return JSONResponse({"error": "name requis"}, status_code=400)
        try:
            token = create_agent_token(registry, name, list(scopes))
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return {"name": name, "token": token, "scopes": scopes}

    # API v1 réelle, limitée aux moteurs déjà branchés
    @app.get("/api/v1/projects")
    def v1_projects(request: Request):
        require(request, "view")
        return {"projects": build_state(registry, live, controller)["projects"]}

    @app.get("/api/v1/services")
    def v1_services(request: Request):
        require(request, "view")
        return {"services": build_service_views(registry, live, controller)}

    @app.get("/api/v1/services/{service_id}")
    def v1_service(service_id: int, request: Request):
        row = registry.get(service_id)
        if not row:
            return JSONResponse({"error": {"code": "not_found", "message": "Service introuvable"}}, status_code=404)
        require(request, "view", row)
        return row

    @app.post("/api/v1/services/{service_id}/start")
    def v1_start(service_id: int, request: Request, body: dict | None = None):
        return _run_action(request, "start", service_id, body)

    @app.post("/api/v1/services/{service_id}/stop")
    def v1_stop(service_id: int, request: Request, body: dict | None = None):
        return _run_action(request, "stop", service_id, body)

    @app.post("/api/v1/services/{service_id}/restart")
    def v1_restart(service_id: int, request: Request, body: dict | None = None):
        return _run_action(request, "restart", service_id, body)

    @app.get("/api/v1/services/{service_id}/diagnose")
    def v1_diagnose(service_id: int, request: Request):
        require(request, "diagnose", registry.get(service_id))
        return service_diagnose(service_id)

    @app.get("/api/v1/system/resources")
    def v1_resources(request: Request):
        require(request, "view")
        return live.stats

    @app.get("/api/v1/system/ports")
    def v1_ports(request: Request):
        require(request, "view")
        return {"ports": build_state(registry, live, controller)["ports"]}

    @app.get("/api/v1/llm/status")
    def v1_llm(request: Request):
        require(request, "view")
        return llm_status()

    @app.post("/api/v1/llm/models/load")
    def v1_load(body: dict, request: Request):
        require(request, "load_model")
        address = registry.get_setting("llm_address", settings.llm_address)
        try:
            return llm_mod.load_model(address, str(body.get("model") or ""), registry.get_setting("llm_token"))
        except Exception as exc:
            return JSONResponse({"error": str(exc)}, status_code=502)

    @app.post("/api/v1/llm/models/unload")
    def v1_unload(body: dict, request: Request):
        require(request, "unload_model")
        address = registry.get_setting("llm_address", settings.llm_address)
        try:
            return llm_mod.unload_model(address, str(body.get("instance_id") or body.get("model") or ""), registry.get_setting("llm_token"))
        except Exception as exc:
            return JSONResponse({"error": str(exc)}, status_code=502)

    @app.post("/mcp")
    async def mcp_endpoint(request: Request):
        payload = await request.json()
        method = payload.get("method")
        req_id = payload.get("id")
        actor = actor_of(request)
        if actor.get("kind") == "anonymous" and method not in {"initialize", "notifications/initialized"}:
            return JSONResponse({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32001, "message": "token agent requis"}}, status_code=401)
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"protocolVersion": "2024-11-05", "serverInfo": {"name": "studio-control", "version": "0.2.0"}, "capabilities": {"tools": {}}}}
        if method == "tools/list":
            require(request, "view")
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": list_tools()}}
        if method == "notifications/initialized":
            return JSONResponse({"ok": True})
        if method != "tools/call":
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "méthode inconnue"}}
        params = payload.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        services = build_service_views(registry, live, controller)
        try:
            if name == "list_projects":
                require(request, "view")
                result = build_state(registry, live, controller)["projects"]
            elif name == "list_services":
                require(request, "view")
                result = services
            elif name in {"get_service", "get_service_status", "get_service_health", "diagnose_service"}:
                svc = resolve_service(services, args.get("service_id"), args.get("query"))
                require(request, "view" if name != "diagnose_service" else "diagnose", svc)
                result = svc if name != "diagnose_service" else diagnose_service(svc, svc.get("live"), bool(live.docker.get("available")))
            elif name == "list_ports":
                require(request, "view")
                result = build_state(registry, live, controller)["ports"]
            elif name == "get_system_resources":
                require(request, "view")
                result = live.stats
            elif name == "list_llm_models":
                require(request, "view")
                result = llm_status()
            elif name in {"start_service", "stop_service", "restart_service"}:
                svc = resolve_service(services, args.get("service_id"), args.get("query"))
                action = name.split("_", 1)[0]
                actor = require(request, action, svc)
                fn = {"start": controller.start, "stop": controller.stop, "restart": controller.restart}[action]
                result = fn(svc["id"], confirm=bool(args.get("confirm")), actor=actor)
                registry.add_audit(actor=actor.get("name"), origin="mcp", service_id=svc["id"], action=action, result="ok")
            elif name == "scan_services":
                require(request, "scan")
                live.refresh()
                result = {"ok": True}
            else:
                raise ValueError("outil interdit ou inconnu")
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": __import__("json").dumps(result, default=str)}]}}
        except (ActionError, PermissionDenied, ValueError) as exc:
            registry.add_audit(actor=actor.get("name"), origin="mcp", action=name or "", result="denied", error=str(exc))
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(exc)}}

    return app
