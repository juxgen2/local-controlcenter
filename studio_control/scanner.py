"""Découverte des processus et des ports TCP en écoute sur macOS."""

from __future__ import annotations

import os
import re
import subprocess
import time
from collections import defaultdict

import psutil

from .identity import discovered_key, display_command, fingerprint, normalize_cmdline
from .redact import redact

SYSTEM_NAMES = {
    "launchd", "kernel_task", "WindowServer", "loginwindow", "Dock",
    "Finder", "lsd", "coreaudiod", "mDNSResponder", "rapportd",
    "ControlCenter", "SystemUIServer", "corespotlightd", "mdworker",
    "powerd", "notifyd", "logd", "thermalmonitord",
}

SYSTEM_PATH_PREFIXES = ("/System/Library", "/usr/libexec", "/usr/sbin", "/sbin")

DESKTOP_NAMES = {
    "Google Chrome", "Google Chrome Helper", "Chromium", "Safari", "Firefox",
    "Code Helper", "Code Helper (Renderer)", "Code Helper (Plugin)", "Cursor",
    "Cursor Helper", "cursorsandbox", "LM Studio", "Slack", "Discord",
    "Spotify", "Notion", "Figma", "Terminal", "iTerm2", "Warp",
}

_CPU_SAMPLES: dict[int, tuple[float, float]] = {}

__all__ = [
    "detect_technology", "discovered_key", "is_system_process", "normalize_cmdline",
    "scan_listening", "scan_system_stats",
]


def detect_technology(exe: str | None, cmdline: list[str], name: str) -> str:
    blob = " ".join([exe or "", *cmdline, name]).lower()
    if "docker-proxy" in blob or "com.docker" in blob:
        return "Docker"
    if re.search(r"\bpython([0-9.]*)\b", blob) or "/python" in blob:
        return "Python"
    if re.search(r"\bnode\b", blob) or "nodejs" in blob:
        return "Node.js"
    if re.search(r"\bjava\b", blob):
        return "Java"
    if re.search(r"\bruby\b", blob):
        return "Ruby"
    if re.search(r"(^|/)go$", exe or "") or re.search(r"\bgo\b", " ".join(cmdline).lower()):
        return "Go"
    if re.search(r"\bphp\b", blob):
        return "PHP"
    if "postgres" in blob:
        return "PostgreSQL"
    if "mysql" in blob or "mysqld" in blob:
        return "MySQL"
    if "redis" in blob:
        return "Redis"
    if "nginx" in blob:
        return "Nginx"
    if "apache" in blob or "httpd" in blob:
        return "Apache"
    if "mongod" in blob:
        return "MongoDB"
    return "Autre"


def is_desktop_app(name: str, exe: str | None) -> bool:
    if name in DESKTOP_NAMES or name.startswith("Google Chrome") or name.startswith("Code Helper"):
        return True
    path = (exe or "").lower()
    return any(token in path for token in (
        "/google chrome.app/", "/cursor.app/", "/visual studio code.app/",
        "/lm studio.app/", "/safari.app/",
    ))


def is_system_process(name: str, exe: str | None, username: str | None, current_user: str) -> bool:
    if name in SYSTEM_NAMES or name.startswith("com.apple."):
        return True
    if exe and exe.startswith(SYSTEM_PATH_PREFIXES):
        return True
    if username and username != current_user:
        return True
    return False


def _lsof_listening() -> dict[int, list[tuple[str, int]]]:
    result: dict[int, list[tuple[str, int]]] = defaultdict(list)
    try:
        out = subprocess.run(
            ["lsof", "-iTCP", "-sTCP:LISTEN", "-P", "-n", "-F", "pnl"],
            capture_output=True, text=True, timeout=5,
        ).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return result
    pid: int | None = None
    for line in out.splitlines():
        if line.startswith("p") and line[1:].isdigit():
            pid = int(line[1:])
        elif line.startswith("n") and pid is not None:
            m = re.match(r"^(.+):(\d+)$", line[1:])
            if m:
                result[pid].append((m.group(1).strip("[]"), int(m.group(2))))
    return result


def _process_info(pid: int, current_user: str) -> dict | None:
    try:
        proc = psutil.Process(pid)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return None
    try:
        name = proc.name()
    except psutil.Error:
        name = "inconnu"
    try:
        cmdline = proc.cmdline()
    except (psutil.AccessDenied, psutil.Error):
        cmdline = []
    try:
        cwd = proc.cwd()
    except (psutil.AccessDenied, psutil.Error):
        cwd = None
    try:
        exe = proc.exe()
    except (psutil.AccessDenied, psutil.Error):
        exe = None
    try:
        username = proc.username()
    except (psutil.AccessDenied, psutil.Error):
        username = None
    try:
        rss = proc.memory_info().rss
    except (psutil.AccessDenied, psutil.Error):
        rss = None
    try:
        create_time = proc.create_time()
    except (psutil.NoSuchProcess, psutil.Error):
        create_time = None
    try:
        ppid = proc.ppid()
    except (psutil.NoSuchProcess, psutil.Error):
        ppid = None
    cpu_pct = 0.0
    try:
        cpu_time = proc.cpu_times().user + proc.cpu_times().system
        now = time.monotonic()
        prev = _CPU_SAMPLES.get(pid)
        if prev and now > prev[1]:
            cpu_pct = round((cpu_time - prev[0]) / (now - prev[1]) * 100, 1)
        _CPU_SAMPLES[pid] = (cpu_time, now)
    except (psutil.NoSuchProcess, psutil.Error):
        pass
    desktop = is_desktop_app(name, exe)
    system = is_system_process(name, exe, username, current_user)
    return {
        "pid": pid,
        "ppid": ppid,
        "name": name,
        "cmdline": cmdline,
        "command": display_command(cmdline),
        "cwd": cwd,
        "exe": exe,
        "username": username,
        "rss": rss,
        "create_time": create_time,
        "uptime": round(time.time() - create_time) if create_time else None,
        "cpu": cpu_pct,
        "technology": detect_technology(exe, cmdline, name),
        "is_system": system,
        "is_desktop": desktop,
        "fingerprint": fingerprint(cwd, cmdline, exe),
        "kind": "desktop" if desktop else ("system" if system else "service"),
    }


def scan_listening() -> list[dict]:
    current_user = os.environ.get("USER") or "unknown"
    by_pid: dict[int, list[tuple[str, int]]] = defaultdict(list)
    try:
        pids = psutil.pids()
    except (PermissionError, psutil.Error):
        pids = []
    for pid in pids:
        try:
            conns = psutil.Process(pid).net_connections(kind="inet")
        except (psutil.AccessDenied, psutil.NoSuchProcess, psutil.Error, PermissionError):
            continue
        for conn in conns:
            if conn.status == psutil.CONN_LISTEN and conn.laddr:
                by_pid[pid].append((conn.laddr.ip, conn.laddr.port))
    if not by_pid:
        by_pid.update(_lsof_listening())
    services: list[dict] = []
    seen_pids = set(by_pid)
    for pid, sockets in by_pid.items():
        info = _process_info(pid, current_user)
        if info is None:
            continue
        sockets = sorted(set(sockets), key=lambda s: s[1])
        ports = sorted({p for _, p in sockets})
        info["sockets"] = [{"address": a, "port": p} for a, p in sockets]
        info["ports"] = ports
        info["is_docker_proxy"] = "docker-proxy" in info["name"].lower()
        first_port = ports[0] if ports else None
        info["url"] = f"http://127.0.0.1:{first_port}" if first_port else ""
        services.append(info)
    for pid in list(_CPU_SAMPLES):
        if pid not in seen_pids:
            _CPU_SAMPLES.pop(pid, None)
    return sorted(services, key=lambda s: (s["is_system"], -s["cpu"], s["name"].lower()))


def scan_system_stats() -> dict:
    vm = psutil.virtual_memory()
    pressure = None
    try:
        pressure = getattr(psutil, "swap_memory")().percent
    except (psutil.Error, AttributeError):
        pressure = None
    return {
        "cpu_percent": round(psutil.cpu_percent(interval=None), 1),
        "memory_used": vm.used,
        "memory_total": vm.total,
        "memory_percent": round(vm.used / vm.total * 100, 1) if vm.total else 0.0,
        "memory_available": getattr(vm, "available", None),
        "swap_percent": pressure,
        "boot_time": psutil.boot_time(),
    }
