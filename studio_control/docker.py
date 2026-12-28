"""Supervision Docker via la CLI. Jamais d'erreur bloquante si Docker est absent."""

from __future__ import annotations

import json
import re
import subprocess

from .redact import redact

# runner injectable pour les tests
def _run(args: list[str], timeout: int = 10) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)


def _labels(raw: str) -> dict:
    try:
        return json.loads(raw) if raw else {}
    except (TypeError, ValueError):
        return {}


_PORT_RE = re.compile(r"(?:0\.0\.0\.0|\[::\]|127\.0\.0\.1)?:(\d+)->\d+/tcp")


def parse_host_ports(ports_str: str) -> list[int]:
    if not ports_str:
        return []
    return sorted({int(m.group(1)) for m in _PORT_RE.finditer(ports_str)})


def docker_available() -> dict:
    try:
        r = _run(["info", "--format", "{{.ServerVersion}}"], timeout=5)
    except FileNotFoundError:
        return {"available": False, "version": None, "error": "Docker CLI introuvable"}
    except subprocess.TimeoutExpired:
        return {"available": False, "version": None, "error": "Docker ne répond pas"}
    if r.returncode != 0:
        return {"available": False, "version": None, "error": "Docker daemon arrêté"}
    return {"available": True, "version": r.stdout.strip() or None, "error": None}


def parse_container(line: str) -> dict | None:
    try:
        c = json.loads(line)
    except ValueError:
        return None
    labels = _labels(c.get("Labels", ""))
    project = labels.get("com.docker.compose.project", "")
    return {
        "id": c.get("ID", ""),
        "name": (c.get("Names") or "").strip("/"),
        "image": c.get("Image", ""),
        "status": c.get("Status", ""),
        "state": c.get("State", ""),
        "created": c.get("CreatedAt", ""),
        "ports": parse_host_ports(c.get("Ports", "")),
        "project": project,
        "compose_working_dir": labels.get("com.docker.compose.project.working_dir", ""),
        "compose_config_files": [
            f for f in labels.get("com.docker.compose.project.config_files", "").split(",") if f
        ],
        "running": c.get("State") == "running",
    }


def list_containers() -> dict:
    info = docker_available()
    if not info["available"]:
        return {"available": False, "error": info["error"], "containers": [], "projects": []}
    try:
        r = _run(["ps", "-a", "--format", "{{json .}}"], timeout=10)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "error": str(exc), "containers": [], "projects": []}
    if r.returncode != 0:
        return {"available": False, "error": r.stderr.strip() or "docker ps a échoué",
                "containers": [], "projects": []}
    containers = [c for c in (parse_container(l) for l in r.stdout.splitlines() if l.strip()) if c]
    projects: dict[str, dict] = {}
    for c in containers:
        if not c["project"]:
            continue
        p = projects.setdefault(c["project"], {
            "name": c["project"],
            "working_dir": c["compose_working_dir"],
            "config_files": c["compose_config_files"],
            "containers": [],
        })
        p["containers"].append(c["name"])
        if not p["working_dir"]:
            p["working_dir"] = c["compose_working_dir"]
        if not p["config_files"]:
            p["config_files"] = c["compose_config_files"]
    return {"available": True, "error": None, "version": info.get("version"), "containers": containers,
            "projects": sorted(projects.values(), key=lambda p: p["name"])}


def _exec(args: list[str], timeout: int = 60) -> dict:
    try:
        r = _run(args, timeout=timeout)
    except FileNotFoundError:
        return {"ok": False, "error": "Docker CLI introuvable"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Commande Docker dépassée ({timeout}s) : {' '.join(args)}"}
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or r.stdout).strip()[:500] or "Échec Docker"}
    return {"ok": True, "output": r.stdout.strip()}


def container_action(name: str, action: str) -> dict:
    if action not in ("start", "stop", "restart"):
        return {"ok": False, "error": f"Action inconnue : {action}"}
    return _exec([action, name])


def _compose_base(project: str, working_dir: str, config_files: list[str]) -> list[str]:
    base = ["compose"]
    for f in config_files:
        base += ["-f", f]
    if working_dir:
        base += ["--project-directory", working_dir]
    base += ["-p", project]
    return base


def compose_action(project: str, action: str, working_dir: str = "", config_files: list[str] | None = None) -> dict:
    base = _compose_base(project, working_dir, config_files or [])
    if action == "up":
        return _exec([*base, "up", "-d"])
    if action == "down":
        return _exec([*base, "down"])
    if action == "restart":
        return _exec([*base, "restart"])
    return {"ok": False, "error": f"Action inconnue : {action}"}


def compose_logs(project: str, tail: int = 200) -> dict:
    try:
        r = _run(["compose", "-p", project, "logs", "--tail", str(tail), "--no-log-prefix"], timeout=15)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": str(exc), "logs": ""}
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "").strip()[:300], "logs": ""}
    return {"ok": True, "logs": redact(r.stdout)}


def container_logs(name: str, tail: int = 200) -> dict:
    try:
        r = _run(["logs", "--tail", str(tail), "--timestamps", name], timeout=15)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": str(exc), "logs": ""}
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "").strip()[:300], "logs": ""}
    return {"ok": True, "logs": redact(r.stdout)}