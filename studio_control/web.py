"""Application FastAPI : pages + API JSON. Lecture seule au Lot 1."""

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
from .config import Settings
from .controller import ActionError, Controller
from .db import Registry
from .redact import redact

BASE_DIR = Path(__file__).resolve().parent


class LiveState:
    """Dernier snapshot de découverte (scan, stats, Docker)."""

    def __init__(self, registry: Registry):
        self.registry = registry
        self.lock = threading.Lock()
        self.services: list[dict] = []
        self.stats: dict = {}
        self.docker: dict = {"available": False, "containers": [], "projects": []}
        self.scanned_at: float | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def refresh(self) -> None:
        with self.lock:
            self.services = scanner.scan_listening()
            self.stats = scanner.scan_system_stats()
            self.docker = docker_mod.list_containers()
            self.scanned_at = time.time()
            self._auto_register()

    def _auto_register(self) -> None:
        """Enregistre les services applicatifs détectés (sans écraser l'édition manuelle)."""
        for svc in self.services:
            if svc["is_system"] or svc["is_docker_proxy"]:
                continue
            self.registry.upsert_discovered({
                "key": scanner.discovered_key(svc["cwd"], svc["cmdline"]),
                "name": svc["name"],
                "type": "native",
                "cwd": svc["cwd"] or "",
                "last_seen_command": svc["command"],
                "observed_ports": svc["ports"],
                "url": svc["url"],
                "discovered": True,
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
            })

    def start_background(self, interval: float) -> None:
        def loop():
            while not self._stop.wait(interval):
                try:
                    self.refresh()
                except Exception:
                    pass
        self._thread = threading.Thread(target=loop, daemon=True, name="scan-loop")
        self._thread.start()

    def stop_background(self) -> None:
        self._stop.set()


def _live_for(row: dict, live: LiveState) -> dict | None:
    if row["type"] == "native":
        for svc in live.services:
            if scanner.discovered_key(svc["cwd"], svc["cmdline"]) == row["key"]:
                return svc
        return None
    if row["type"] == "docker":
        for c in live.docker.get("containers", []):
            if f"docker:{c['name']}" == row["key"]:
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
    for row in registry.list_all():
        info = _live_for(row, live)
        view = dict(row)
        view["live"] = info
        view["status"] = controller.status_for(row, info) if controller else _status(row, info, live)
        view["command_display"] = redact(row.get("last_seen_command") or row.get("start_command") or "")
        views.append(view)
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
    return {
        "scanned_at": live.scanned_at,
        "stats": live.stats,
        "docker": live.docker,
        "services": services,
        "system_services": system,
        "ports": ports,
        "counts": {
            "active": running,
            "stopped": len(services) - running,
            "ports": len({p["port"] for p in ports}),
            "system": len(system),
        },
    }


def create_app(settings: Settings | None = None, registry: Registry | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.ensure_dirs()
    registry = registry or Registry(settings.db_path)
    live = LiveState(registry)
    controller = Controller(settings, registry, live)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        live.refresh()
        live.start_background(settings.scan_interval)
        yield
        live.stop_background()

    app = FastAPI(title="Studio Control", lifespan=lifespan)

    # Protection CSRF simple : les POST/PATCH/DELETE ne sont acceptés que
    # depuis une origine locale (navigateur). Les appels sans Origin (curl) passent.
    @app.middleware("http")
    async def guard_origin(request: Request, call_next):
        if request.method in ("POST", "PATCH", "DELETE", "PUT"):
            origin = request.headers.get("origin") or request.headers.get("referer", "")
            if origin:
                host = urlparse(origin).hostname
                if host not in ("127.0.0.1", "localhost", "::1"):
                    return JSONResponse({"error": "Origine refusée"}, status_code=403)
        return await call_next(request)

    templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        return templates.TemplateResponse(request, "index.html")

    @app.get("/api/health")
    def health():
        return {"ok": True, "version": "0.1.0", "docker": live.docker.get("available", False)}

    @app.get("/api/state")
    def state():
        return build_state(registry, live, controller)

    # -- IA locale / LM Studio ------------------------------------------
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
        return llm_mod.status(address)

    @app.post("/api/scan")
    def scan():
        live.refresh()
        return build_state(registry, live, controller)

    # -- Registre --------------------------------------------------------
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
        }
        return registry.insert(row)

    @app.patch("/api/services/{service_id}")
    def update_service(service_id: int, body: dict):
        current = registry.get(service_id)
        if not current:
            return JSONResponse({"error": "Service introuvable"}, status_code=404)
        fields: dict = {}
        for f in ("name", "description", "type", "cwd", "virtualenv", "url", "category"):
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
                fields["start_command_validated"] = False  # nouvelle commande = non validée
        if "start_command_validated" in body:
            fields["start_command_validated"] = bool(body["start_command_validated"])
        return registry.update(service_id, fields)

    @app.delete("/api/services/{service_id}")
    def delete_service(service_id: int):
        if not registry.delete(service_id):
            return JSONResponse({"error": "Service introuvable"}, status_code=404)
        return {"ok": True}

    # -- Contrôle --------------------------------------------------------
    def _run_action(action_name: str, service_id: int, body: dict | None):
        confirm = bool((body or {}).get("confirm", False))
        try:
            fn = {"start": controller.start, "stop": controller.stop, "restart": controller.restart}[action_name]
            return fn(service_id, confirm=confirm)
        except ActionError as exc:
            return JSONResponse({"error": str(exc)}, status_code=exc.status)

    @app.post("/api/services/{service_id}/start")
    def start_service(service_id: int, body: dict | None = None):
        return _run_action("start", service_id, body)

    @app.post("/api/services/{service_id}/stop")
    def stop_service(service_id: int, body: dict | None = None):
        return _run_action("stop", service_id, body)

    @app.post("/api/services/{service_id}/restart")
    def restart_service(service_id: int, body: dict | None = None):
        return _run_action("restart", service_id, body)

    @app.get("/api/services/{service_id}/logs")
    def service_logs(service_id: int, tail: int = 200):
        try:
            return controller.read_logs(service_id, tail=tail)
        except ActionError as exc:
            return JSONResponse({"error": str(exc)}, status_code=exc.status)

    # -- Docker direct ---------------------------------------------------
    @app.post("/api/docker/containers/{name}/{action}")
    def docker_container_action(name: str, action: str):
        result = docker_mod.container_action(name, action)
        if not result["ok"]:
            return JSONResponse({"error": result["error"]}, status_code=502)
        return result

    @app.get("/api/docker/containers/{name}/logs")
    def docker_container_logs(name: str, tail: int = 200):
        return docker_mod.container_logs(name, tail=tail)

    @app.post("/api/docker/projects/{project}/{action}")
    def docker_project_action(project: str, action: str):
        info = next((p for p in live.docker.get("projects", []) if p["name"] == project), {})
        result = docker_mod.compose_action(
            project, action, working_dir=info.get("working_dir", ""), config_files=info.get("config_files") or []
        )
        if not result["ok"]:
            return JSONResponse({"error": result["error"]}, status_code=502)
        return result

    return app