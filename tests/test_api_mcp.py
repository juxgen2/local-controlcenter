from fastapi.testclient import TestClient

from studio_control.config import Settings
from studio_control.web import create_app


def _client(tmp_path):
    settings = Settings(host="127.0.0.1", port=0, data_dir=tmp_path)
    return TestClient(create_app(settings))


def test_state_includes_projects(tmp_path):
    client = _client(tmp_path)
    data = client.get("/api/state").json()
    assert "projects" in data
    assert isinstance(data["projects"], list)


def test_v1_requires_token_for_agent_write(tmp_path):
    client = _client(tmp_path)
    created = client.post("/api/services", json={"name": "X", "cwd": "/tmp", "start_command": "sleep 1"}).json()
    denied = client.post(f"/api/v1/services/{created['id']}/stop", json={}, headers={"Authorization": "Bearer nope"})
    assert denied.status_code in {400, 403, 404}


def test_mcp_requires_token(tmp_path):
    client = _client(tmp_path)
    response = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert response.status_code == 401


def test_agent_token_read_cannot_stop(tmp_path):
    client = _client(tmp_path)
    token = client.post("/api/tokens", json={"name": "hermes", "scopes": ["read"]}).json()["token"]
    created = client.post("/api/services", json={"name": "Y", "cwd": "/tmp"}).json()
    response = client.post(
        f"/api/v1/services/{created['id']}/stop",
        json={},
        headers={"Authorization": f"Bearer {token}", "Origin": "http://127.0.0.1:8765"},
    )
    assert response.status_code == 403


def test_migrated_service_denies_agents(tmp_path):
    client = _client(tmp_path)
    created = client.post("/api/services", json={
        "name": "Z", "cwd": "/tmp", "start_command": "sleep 1", "start_command_validated": True,
    }).json()
    assert created["agent_policy"] == "deny"
    token = client.post("/api/tokens", json={"name": "althea", "scopes": ["read", "write"]}).json()["token"]
    response = client.post(
        f"/api/v1/services/{created['id']}/start",
        json={},
        headers={"Authorization": f"Bearer {token}", "Origin": "http://127.0.0.1:8765"},
    )
    assert response.status_code == 403
