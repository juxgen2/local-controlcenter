import pytest

from studio_control.db import Registry


@pytest.fixture()
def reg(tmp_path):
    return Registry(tmp_path / "test.db")


def test_insert_get_delete(reg):
    row = reg.insert({"key": "manual:1", "name": "Test", "type": "native", "ports": [8000], "favorite": True})
    assert row["id"] and row["ports"] == [8000] and row["favorite"] is True
    assert reg.get(row["id"])["name"] == "Test"
    assert reg.delete(row["id"]) is True
    assert reg.get(row["id"]) is None


def test_upsert_discovered_no_duplicate_on_pid_change(reg):
    base = {"key": "native:abc", "name": "Python", "type": "native", "cwd": "/tmp",
            "last_seen_command": "python -m http.server 8000", "observed_ports": [8000]}
    first = reg.upsert_discovered(dict(base))
    # même clé, PID différent (simulé par des ports/commande inchangés) : pas de doublon
    second = reg.upsert_discovered(dict(base, observed_ports=[8000, 8001]))
    assert first["id"] == second["id"]
    assert len(reg.list_all()) == 1
    assert reg.get(first["id"])["observed_ports"] == [8000, 8001]


def test_update_preserves_flags_not_provided(reg):
    row = reg.insert({"key": "manual:2", "name": "X", "start_command_validated": True, "favorite": True})
    reg.update(row["id"], {"last_action": "start"})
    after = reg.get(row["id"])
    assert after["start_command_validated"] is True
    assert after["favorite"] is True


def test_update_sets_fields(reg):
    row = reg.insert({"key": "manual:3", "name": "Y", "start_command": "a", "start_command_validated": True})
    reg.update(row["id"], {"start_command": "b"})
    assert reg.get(row["id"])["start_command"] == "b"


def test_app_settings_are_persistent(reg):
    assert reg.get_setting("llm_address", "127.0.0.1:1234") == "127.0.0.1:1234"
    reg.set_setting("llm_address", "localhost:1235")
    assert reg.get_setting("llm_address") == "localhost:1235"
    reg.set_setting("llm_address", "127.0.0.1:1236")
    assert reg.get_setting("llm_address") == "127.0.0.1:1236"