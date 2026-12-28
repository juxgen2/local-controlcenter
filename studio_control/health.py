"""Health checks déterministes, distincts du simple PID."""

from __future__ import annotations

import socket
import time
from urllib.error import URLError
from urllib.request import urlopen

from .db import Registry


def check_tcp(host: str, port: int, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def check_http(url: str, timeout: float = 1.0) -> bool:
    try:
        with urlopen(url, timeout=timeout) as response:
            return 200 <= response.status < 500
    except (URLError, TimeoutError, OSError, ValueError):
        return False


def evaluate_service(service: dict, live: dict | None) -> dict:
    runtime = "running" if live or service.get("status") == "running" else "stopped"
    ports = service.get("observed_ports") or service.get("ports") or []
    url = service.get("url") or ""
    health = "unknown"
    detail = "aucun contrôle suffisant"
    if runtime != "running":
        health = "stopped"
        detail = "processus absent"
    elif url and check_http(url):
        health = "healthy"
        detail = "HTTP OK"
    elif ports and check_tcp("127.0.0.1", int(ports[0])):
        health = "healthy"
        detail = f"TCP {ports[0]} accessible"
    elif runtime == "running":
        health = "unknown"
        detail = "processus présent, santé non établie"
    return {
        "runtime_status": runtime,
        "health_status": health,
        "detail": detail,
        "checked_at": time.time(),
    }


def refresh_health(registry: Registry, views: list[dict]) -> None:
    for view in views:
        result = evaluate_service(view, view.get("live"))
        registry._execute(
            "INSERT INTO health_results (service_id, runtime_status, health_status, detail, checked_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(service_id) DO UPDATE SET runtime_status=excluded.runtime_status, "
            "health_status=excluded.health_status, detail=excluded.detail, checked_at=excluded.checked_at",
            (view["id"], result["runtime_status"], result["health_status"], result["detail"], result["checked_at"]),
        )
        registry.update(view["id"], {
            "runtime_status": result["runtime_status"],
            "health_status": result["health_status"],
        })
