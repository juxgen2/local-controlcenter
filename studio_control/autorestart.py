"""Auto-restart local, désactivé par défaut, un seul worker."""

from __future__ import annotations

import threading
import time

from .controller import ActionError, Controller
from .db import Registry


class AutoRestartWorker:
    def __init__(self, registry: Registry, controller: Controller):
        self.registry = registry
        self.controller = controller
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._attempts: dict[int, list[float]] = {}

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="autorestart-worker")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(8):
            try:
                self.tick()
            except Exception:
                pass

    def tick(self) -> None:
        now = time.time()
        for row in self.registry.list_all():
            mode = row.get("auto_restart") or "disabled"
            if mode == "disabled":
                continue
            if row.get("management_level") == "system":
                continue
            if not row.get("start_command_validated"):
                continue
            if row.get("last_action") == "stop":
                continue
            unhealthy = mode == "restart_on_unhealthy" and row.get("health_status") == "unhealthy"
            crashed = mode == "restart_on_crash" and row.get("runtime_status") == "stopped" and row.get("last_action") == "start"
            if not (unhealthy or crashed):
                continue
            stamps = [t for t in self._attempts.get(row["id"], []) if now - t < 600]
            if len(stamps) >= 3:
                continue
            try:
                self.controller.start(row["id"], actor={"kind": "human", "name": "auto-recovery", "scopes": ["admin"]})
                stamps.append(now)
                self._attempts[row["id"]] = stamps
                self.registry.add_audit(actor="auto-recovery", origin="auto-recovery", service_id=row["id"], action="start", result="ok")
            except ActionError as exc:
                self.registry.add_audit(actor="auto-recovery", origin="auto-recovery", service_id=row["id"], action="start", result="failed", error=str(exc))
