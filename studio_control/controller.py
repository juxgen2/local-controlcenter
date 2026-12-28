"""Contrôle des services : start / stop / restart / logs.

Sécurité : jamais d'arrêt de Studio Control lui-même, vérification d'identité
avant SIGTERM, verrou par service contre les actions simultanées contradictoires,
pas d'exécution de commande non validée par l'utilisateur.
"""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import threading
import time

import psutil

from . import docker as docker_mod
from .config import Settings
from .db import Registry
from .redact import redact
from .identity import fingerprint, looks_redacted, normalize_cmdline
from .permissions import PermissionDenied, authorize


class ActionError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class Controller:
    def _authorize(self, actor: dict | None, action: str, row: dict) -> None:
        actor = actor or {"kind": "human", "name": "human", "scopes": ["admin"]}
        try:
            authorize(actor, action, row)
        except PermissionDenied as exc:
            raise ActionError(str(exc), exc.status) from exc

    def __init__(self, settings: Settings, registry: Registry, live):
        self.settings = settings
        self.registry = registry
        self.live = live
        self._locks: dict[int, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self._pending: dict[int, tuple[str, float]] = {}  # id -> (action, timestamp)

    # -- verrous ---------------------------------------------------------
    def _lock_for(self, service_id: int) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(service_id, threading.Lock())

    def _mark_pending(self, service_id: int, action: str) -> None:
        self._pending[service_id] = (action, time.time())

    def _clear_pending(self, service_id: int) -> None:
        self._pending.pop(service_id, None)

    # -- protection ------------------------------------------------------
    def _own_pids(self) -> set[int]:
        # Seulement le serveur et ses ancêtres : les enfants (services démarrés
        # par Studio Control) doivent au contraire pouvoir être arrêtés.
        pids = {os.getpid()}
        try:
            proc = psutil.Process(os.getpid())
            while proc.ppid():
                pids.add(proc.ppid())
                proc = psutil.Process(proc.ppid())
        except (psutil.NoSuchProcess, psutil.Error):
            pass
        return pids

    def _is_self_process(self, pid: int) -> bool:
        if pid in self._own_pids():
            return True
        try:
            cmd = " ".join(psutil.Process(pid).cmdline()).lower()
        except (psutil.NoSuchProcess, psutil.Error):
            return False
        return "studio_control" in cmd or "-m studio_control" in cmd

    # -- statut ----------------------------------------------------------
    def status_for(self, row: dict, live_info: dict | None) -> str:
        if row["type"] == "docker" and live_info is not None:
            if live_info.get("running"):
                return "running"
        if row["type"] == "compose" and live_info is not None:
            names = set(live_info.get("containers", []))
            if any(c["name"] in names and c.get("running") for c in self.live.docker.get("containers", [])):
                return "running"
        if row["type"] == "native":
            managed = row.get("managed_pid")
            if managed and psutil.pid_exists(managed):
                return "running"
            if managed:
                self.registry.update(row["id"], {"managed_pid": None})
            if live_info is not None:
                return "running"
            # port attendu occupé par un processus du même répertoire (lancement externe)
            for port in (row.get("ports") or row.get("observed_ports") or []):
                for svc in self.live.services:
                    if port in svc["ports"] and not svc["is_system"] and row.get("cwd") and svc.get("cwd") == row["cwd"]:
                        return "running"
        pending = self._pending.get(row["id"])
        if pending and time.time() - pending[1] < 15:
            return "starting"
        if row.get("last_error"):
            return "error"
        return "stopped"

    def _set_error(self, row: dict, message: str) -> None:
        self.registry.update(row["id"], {"last_error": message, "last_action": "error", "last_action_at": time.time()})

    def _set_action(self, row: dict, action: str) -> None:
        self.registry.update(row["id"], {"last_action": action, "last_action_at": time.time(), "last_error": ""})

    # -- dispatch --------------------------------------------------------
    def start(self, service_id: int, confirm: bool = False, actor: dict | None = None) -> dict:
        row = self.registry.get(service_id)
        if not row:
            raise ActionError("Service introuvable", 404)
        self._authorize(actor, "start", row)
        with self._lock_for(service_id):
            if row["type"] == "docker":
                return self._docker_action(row, "start", confirm)
            if row["type"] == "compose":
                return self._compose_action(row, "up", confirm)
            return self._native_start(row)

    def stop(self, service_id: int, confirm: bool = False, actor: dict | None = None) -> dict:
        row = self.registry.get(service_id)
        if not row:
            raise ActionError("Service introuvable", 404)
        self._authorize(actor, "stop", row)
        with self._lock_for(service_id):
            if row["type"] == "docker":
                return self._docker_action(row, "stop", confirm)
            if row["type"] == "compose":
                return self._compose_action(row, "down", confirm)
            return self._native_stop(row, confirm)

    def restart(self, service_id: int, confirm: bool = False, actor: dict | None = None) -> dict:
        row = self.registry.get(service_id)
        if not row:
            raise ActionError("Service introuvable", 404)
        self._authorize(actor, "restart", row)
        with self._lock_for(service_id):
            if row["type"] == "docker":
                return self._docker_action(row, "restart", confirm)
            if row["type"] == "compose":
                return self._compose_action(row, "restart", confirm)
            self._native_stop(row, confirm, raise_on_missing=False)
            self._wait_ports_free(row, timeout=8)
            return self._native_start(row)

    # -- Docker ----------------------------------------------------------
    def _docker_action(self, row: dict, action: str, confirm: bool) -> dict:
        result = docker_mod.container_action(row["name"], action)
        if not result["ok"]:
            self._set_error(row, result["error"])
            raise ActionError(result["error"], 502)
        self._set_action(row, action)
        self._mark_pending(row["id"], action)
        return {"ok": True, "action": action, "name": row["name"]}

    def _compose_action(self, row: dict, action: str, confirm: bool) -> dict:
        project = row["name"]
        info = next((p for p in self.live.docker.get("projects", []) if p["name"] == project), {})
        result = docker_mod.compose_action(
            project, action, working_dir=info.get("working_dir") or row.get("cwd", ""),
            config_files=info.get("config_files") or [],
        )
        if not result["ok"]:
            self._set_error(row, result["error"])
            raise ActionError(result["error"], 502)
        self._set_action(row, action)
        self._mark_pending(row["id"], action)
        return {"ok": True, "action": action, "project": project}

    # -- natif : démarrage ----------------------------------------------
    def _expected_ports(self, row: dict) -> list[int]:
        return row.get("ports") or row.get("observed_ports") or []

    def _check_port_conflicts(self, row: dict) -> None:
        mine = self._expected_ports(row)
        if not mine:
            return
        # Scan frais : le snapshot de fond (5 s) peut ne pas encore connaître
        # un service démarré entre-temps.
        from .scanner import scan_listening

        for port in mine:
            for svc in scan_listening():
                if port in svc["ports"] and svc["pid"] != row.get("managed_pid"):
                    raise ActionError(
                        f"Port {port} déjà occupé par {svc['name']} (PID {svc['pid']})", 409
                    )

    def _log_path(self, service_id: int):
        return self.settings.logs_dir / f"{service_id}.log"

    def _native_start(self, row: dict) -> dict:
        if not row.get("start_command"):
            raise ActionError("Aucune commande de démarrage configurée. Éditez le service d'abord.")
        if not row.get("start_command_validated"):
            raise ActionError("La commande de démarrage n'est pas validée. Validez-la dans l'édition du service.")
        self._check_port_conflicts(row)
        try:
            argv = shlex.split(row["start_command"])
        except ValueError as exc:
            raise ActionError(f"Commande invalide : {exc}")
        if not argv:
            raise ActionError("Commande de démarrage vide.")
        env = dict(os.environ)
        venv = row.get("virtualenv", "").strip()
        if venv:
            venv_bin = os.path.join(venv, "bin")
            if argv[0].rsplit("/", 1)[-1] in ("python", "python3") and os.path.isfile(os.path.join(venv_bin, "python")):
                argv[0] = os.path.join(venv_bin, "python")
            env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")
        cwd = row.get("cwd") or os.getcwd()
        if not os.path.isdir(cwd):
            raise ActionError(f"Répertoire de lancement introuvable : {cwd}")
        log_path = self._log_path(row["id"])
        self.settings.ensure_dirs()
        if log_path.exists() and log_path.stat().st_size > self.settings.log_max_bytes:
            data = log_path.read_bytes()[-self.settings.log_max_bytes // 2:]
            log_path.write_bytes(data)
        try:
            log_fh = open(log_path, "ab", buffering=0)
            proc = subprocess.Popen(
                argv, cwd=cwd, stdout=log_fh, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, start_new_session=True, env=env, close_fds=True,
            )
        except OSError as exc:
            self._set_error(row, str(exc))
            raise ActionError(f"Démarrage impossible : {exc}", 500)
        create_time = None
        try:
            create_time = psutil.Process(proc.pid).create_time()
        except (psutil.Error, psutil.NoSuchProcess):
            create_time = None
        self.registry.update(row["id"], {"managed_pid": proc.pid, "last_pid": proc.pid, "last_create_time": create_time, "last_error": ""})
        self._set_action(row, "start")
        self._mark_pending(row["id"], "start")
        time.sleep(0.5)
        exit_code = proc.poll()
        if exit_code is not None:
            self.registry.update(row["id"], {"managed_pid": None})
            msg = f"Le processus s'est arrêté immédiatement (code {exit_code}). Voir les logs."
            self._set_error(row, msg)
            raise ActionError(msg, 500)
        return {"ok": True, "action": "start", "pid": proc.pid}

    # -- natif : arrêt ---------------------------------------------------
    def _candidate_pids(self, row: dict) -> list[int]:
        candidates: list[int] = []
        if row.get("managed_pid") and psutil.pid_exists(row["managed_pid"]):
            candidates.append(row["managed_pid"])
        for port in self._expected_ports(row):
            for svc in self.live.services:
                if port in svc["ports"] and svc["pid"] not in candidates:
                    candidates.append(svc["pid"])
        return candidates

    def _verify_identity(self, row: dict, pid: int) -> tuple[bool, str]:
        """Vérifie que le PID est bien le service attendu. Retourne (ok, motif)."""
        try:
            proc = psutil.Process(pid)
            cmdline = proc.cmdline()
            cwd = proc.cwd()
            username = proc.username()
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.Error):
            return False, "processus inaccessible"
        if self._is_self_process(pid):
            return False, "processus protégé (Studio Control)"
        create_time = None
        exe = None
        try:
            create_time = proc.create_time()
            exe = proc.exe()
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.Error):
            pass
        if row.get("last_pid") and row.get("last_create_time") and pid == row.get("last_pid"):
            if create_time and abs(float(create_time) - float(row["last_create_time"])) > 1.0:
                return False, "PID réutilisé"
        live_fp = fingerprint(cwd, cmdline, exe)
        if row.get("identity_fingerprint") and live_fp == row["identity_fingerprint"]:
            return True, "empreinte concordante"
        if row.get("managed_pid") and pid == row.get("managed_pid"):
            if row.get("last_create_time") and create_time and abs(float(create_time) - float(row["last_create_time"])) > 1.0:
                return False, "PID réutilisé"
            return True, "pid géré par Studio Control"
        expected_cwd = row.get("cwd") or ""
        if expected_cwd and cwd and os.path.realpath(cwd) == os.path.realpath(expected_cwd):
            return True, "répertoire concordant"
        stored = row.get("last_seen_command") or ""
        if stored and not looks_redacted(stored):
            try:
                if normalize_cmdline(cmdline) == normalize_cmdline(shlex.split(stored)):
                    return True, "commande concordante"
            except ValueError:
                pass
        if row.get("start_command"):
            try:
                expected = shlex.split(row["start_command"])
            except ValueError:
                expected = []
            if expected and cmdline and os.path.basename(expected[0]) == os.path.basename(cmdline[0]) and row.get("cwd") and cwd and os.path.realpath(cwd) == os.path.realpath(row["cwd"]):
                return True, "interpréteur et répertoire concordants"
        return False, "identité non vérifiable"

    def _native_stop(self, row: dict, confirm: bool, raise_on_missing: bool = True) -> dict:
        pids = self._candidate_pids(row)
        if not pids:
            if raise_on_missing:
                raise ActionError("Service déjà arrêté : aucun processus trouvé.")
            return {"ok": True, "action": "stop", "note": "déjà arrêté"}
        stopped: list[int] = []
        for pid in pids:
            ok, motif = self._verify_identity(row, pid)
            if not ok:
                if "Studio Control" in motif:
                    raise ActionError("Refus : arrêt de Studio Control interdit.", 403)
                if not confirm:
                    raise ActionError(f"Identité du PID {pid} non vérifiable ({motif}). Confirmez pour forcer l'arrêt.", 409)
            try:
                proc = psutil.Process(pid)
            except psutil.NoSuchProcess:
                continue
            proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(timeout=8)
            except psutil.TimeoutExpired:
                proc.send_signal(signal.SIGKILL)
                proc.wait(timeout=3)
            stopped.append(pid)
        self.registry.update(row["id"], {"managed_pid": None})
        self._set_action(row, "stop")
        self._clear_pending(row["id"])
        return {"ok": True, "action": "stop", "pids": stopped}

    def _wait_ports_free(self, row: dict, timeout: float = 8) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not any(p in svc["ports"] for p in self._expected_ports(row) for svc in self.live.services):
                return
            time.sleep(0.3)

    # -- logs ------------------------------------------------------------
    def read_logs(self, service_id: int, tail: int = 200) -> dict:
        row = self.registry.get(service_id)
        if not row:
            raise ActionError("Service introuvable", 404)
        if row["type"] == "docker":
            return docker_mod.container_logs(row["name"], tail=tail)
        if row["type"] == "compose":
            return docker_mod.compose_logs(row["name"], tail=tail)
        log_path = self._log_path(service_id)
        if not log_path.exists():
            return {"ok": True, "logs": "", "note": "Aucun log : ce service n'a pas été démarré par Studio Control."}
        try:
            lines = log_path.read_text(errors="replace").splitlines()[-tail:]
        except OSError as exc:
            return {"ok": False, "error": str(exc), "logs": ""}
        return {"ok": True, "logs": redact("\n".join(lines))}