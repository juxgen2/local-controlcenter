import os
import socket
import time
import urllib.request

import pytest

from studio_control.config import Settings
from studio_control.controller import ActionError, Controller
from studio_control.db import Registry


class FakeLive:
    services: list = []
    docker: dict = {"available": False, "containers": [], "projects": []}


@pytest.fixture()
def controller(tmp_path):
    settings = Settings(host="127.0.0.1", port=0, data_dir=tmp_path)
    settings.ensure_dirs()
    registry = Registry(settings.db_path)
    return Controller(settings, registry, FakeLive())


def _free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def test_self_protection(controller):
    assert controller._is_self_process(os.getpid()) is True


def test_unvalidated_start_refused(controller):
    row = controller.registry.insert({
        "key": "manual:t1", "name": "T", "cwd": "/tmp",
        "start_command": "python3 -m http.server 18999", "start_command_validated": False,
    })
    with pytest.raises(ActionError):
        controller.start(row["id"])


def test_real_start_and_stop(controller):
    port = _free_port()
    row = controller.registry.insert({
        "key": "manual:t2", "name": "RealSrv", "cwd": "/tmp",
        "start_command": f"python3 -m http.server {port}",
        "start_command_validated": True, "ports": [port],
    })
    started = controller.start(row["id"])
    assert started["ok"] and started["pid"]
    try:
        deadline = time.time() + 5
        while True:
            try:
                assert urllib.request.urlopen(f"http://127.0.0.1:{port}").status == 200
                break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.2)
    finally:
        stopped = controller.stop(row["id"])
    assert stopped["ok"] and stopped["pids"]
    assert controller.registry.get(row["id"])["managed_pid"] is None


def test_port_conflict_detected(controller):
    port = _free_port()
    row = controller.registry.insert({
        "key": "manual:t3", "name": "Occupier", "cwd": "/tmp",
        "start_command": f"python3 -m http.server {port}",
        "start_command_validated": True, "ports": [port],
    })
    controller.start(row["id"])
    try:
        second = controller.registry.insert({
            "key": "manual:t4", "name": "Second", "cwd": "/tmp",
            "start_command": f"python3 -m http.server {port}",
            "start_command_validated": True, "ports": [port],
        })
        with pytest.raises(ActionError) as exc:
            controller.start(second["id"])
        assert str(port) in str(exc.value)
    finally:
        controller.stop(row["id"])