"""File de jobs persistante, un seul worker."""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable

from .db import Registry


class JobWorker:
    def __init__(self, registry: Registry, handlers: dict[str, Callable[[dict[str, Any]], None]]):
        self.registry = registry
        self.handlers = handlers
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self.registry.recover_jobs()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="job-worker")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(0.4):
            job = self.registry.claim_job()
            if not job:
                continue
            handler = self.handlers.get(job["kind"])
            if not handler:
                self.registry.finish_job(job["id"], "failed", f"handler inconnu: {job['kind']}")
                continue
            try:
                payload = json.loads(job.get("payload") or "{}")
                handler(payload)
                self.registry.finish_job(job["id"], "completed")
            except Exception as exc:
                self.registry.finish_job(job["id"], "failed", str(exc)[:500])
