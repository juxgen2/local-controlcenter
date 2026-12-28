"""Diagnostic déterministe avant toute synthèse IA."""

from __future__ import annotations

import os
from pathlib import Path

from .health import check_tcp


def diagnose_service(service: dict, live: dict | None, docker_available: bool) -> dict:
    findings = []
    cwd = service.get("cwd") or ""
    if cwd and not Path(cwd).is_dir():
        findings.append({"code": "cwd_missing", "message": f"Répertoire introuvable : {cwd}"})
    command = service.get("start_command") or ""
    if command:
        exe = command.split()[0]
        if exe.startswith("/") and not os.path.exists(exe):
            findings.append({"code": "exe_missing", "message": f"Exécutable absent : {exe}"})
    if service.get("type") in {"docker", "compose"} and not docker_available:
        findings.append({"code": "docker_down", "message": "Docker indisponible"})
    ports = service.get("ports") or service.get("observed_ports") or []
    if not live and ports:
        for port in ports:
            if check_tcp("127.0.0.1", int(port)):
                findings.append({"code": "port_busy", "message": f"Port {port} déjà utilisé"})
    if live is None and service.get("status") != "running":
        findings.append({"code": "not_running", "message": "Aucun processus associé"})
    if service.get("last_error"):
        findings.append({"code": "last_error", "message": service["last_error"]})
    if not findings:
        findings.append({"code": "ok", "message": "Aucun problème déterministe détecté"})
    return {"service_id": service.get("id"), "findings": findings}
