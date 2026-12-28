import pytest
from fastapi.testclient import TestClient

from studio_control import llm
from studio_control.config import Settings
from studio_control.web import create_app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(host="127.0.0.1", port=0, data_dir=tmp_path)
    return TestClient(create_app(settings))


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_state_shape(client):
    d = client.get("/api/state").json()
    for key in ("stats", "docker", "services", "system_services", "ports", "counts"):
        assert key in d
    assert isinstance(d["services"], list)


def test_csrf_blocks_external_origin(client):
    r = client.post("/api/scan", headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


def test_create_and_patch_service(client):
    r = client.post("/api/services", json={"name": "Manual", "cwd": "/tmp", "start_command": "python3 -m http.server 1"})
    assert r.status_code == 201
    svc = r.json()
    assert svc["start_command_validated"] is False
    r = client.patch(f"/api/services/{svc['id']}", json={"start_command_validated": True})
    assert r.json()["start_command_validated"] is True
    assert client.delete(f"/api/services/{svc['id']}").json()["ok"] is True


def test_changing_command_resets_validation(client):
    svc = client.post("/api/services", json={"name": "V", "cwd": "/tmp", "start_command": "sleep 30", "start_command_validated": True}).json()
    assert svc["start_command_validated"] is True
    r = client.patch(f"/api/services/{svc['id']}", json={"start_command": "sleep 31"})
    assert r.json()["start_command_validated"] is False


def test_unvalidated_start_refused_via_api(client):
    svc = client.post("/api/services", json={"name": "NV", "cwd": "/tmp", "start_command": "sleep 30"}).json()
    r = client.post(f"/api/services/{svc['id']}/start", json={})
    assert r.status_code == 400
    assert "valid" in r.json()["error"].lower()


def test_llm_settings_are_saved_and_status_uses_address(client, monkeypatch):
    monkeypatch.setattr(llm, "status", lambda address: {
        "address": address, "available": True, "model": "Test Model", "models": ["Test Model"], "error": None,
    })
    r = client.get("/api/llm/status")
    assert r.status_code == 200
    assert r.json()["address"] == "127.0.0.1:1234"

    r = client.patch("/api/llm/settings", json={"address": "http://localhost:1235/"})
    assert r.status_code == 200
    assert r.json()["address"] == "localhost:1235"
    assert client.get("/api/llm/status").json()["address"] == "localhost:1235"


def test_llm_settings_reject_invalid_address(client, monkeypatch):
    monkeypatch.setattr(llm, "status", lambda address: {"address": address, "available": False})
    r = client.patch("/api/llm/settings", json={"address": "https://127.0.0.1:1234"})
    assert r.status_code == 400
    assert client.get("/api/llm/status").json()["address"] == "127.0.0.1:1234"