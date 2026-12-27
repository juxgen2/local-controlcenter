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
from . import scanner
from .config import Settings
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


def build_service_views(registry: Registry, live: LiveState) -> list[dict]:
    views = []
    for row in registry.list_all():
        info = _live_for(row, live)
        view = dict(row)
        view["live"] = info
        view["status"] = _status(row, info, live)
        view["command_display"] = redact(row.get("last_seen_command") or row.get("start_command") or "")
        views.append(view)
    return views


def build_state(registry: Registry, live: LiveState) -> dict:
    services = build_service_views(registry, live)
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
        return build_state(registry, live)

    @app.post("/api/scan")
    def scan():
        live.refresh()
        return build_state(registry, live)

    return app