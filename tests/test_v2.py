from pathlib import Path

import pytest

from studio_control.ai_docs import CollectorError, collect_project_docs
from studio_control.config import Settings
from studio_control.db import Registry, backup_database
from studio_control.discovery import scan_root
from studio_control.identity import fingerprint, looks_redacted
from studio_control.llm import normalize_address
from studio_control.permissions import PermissionDenied, authorize
from studio_control.scanner import detect_technology, is_desktop_app


def test_chrome_is_not_go():
    assert detect_technology("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", ["Google Chrome"], "Google Chrome") != "Go"
    assert is_desktop_app("Google Chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def test_fingerprint_not_using_redacted_display():
    fp = fingerprint("/proj", ["python", "-m", "app", "--token", "secret"], "/usr/bin/python")
    assert fp
    assert looks_redacted("python --token ********")


def test_loopback_llm_only():
    with pytest.raises(ValueError):
        normalize_address("http://example.com:1234")


def test_migration_from_v1_copy(tmp_path):
    db = tmp_path / "studio-control.db"
    registry = Registry(db, tmp_path / "backups")
    registry.insert({"key": "native:abc", "name": "Python", "cwd": "/tmp/demo", "type": "native"})
    registry.close()
    again = Registry(db, tmp_path / "backups")
    assert again.schema_version() >= 2
    services = again.list_all()
    assert services[0]["agent_policy"] == "deny"
    assert again.list_projects()
    backup = backup_database(db, tmp_path / "backups")
    assert backup and backup.exists()


def test_disk_scan_fixture(tmp_path):
    project = tmp_path / "autostudio"
    project.mkdir()
    (project / "README.md").write_text("AutoStudio")
    (project / "pyproject.toml").write_text("[project]\nname='autostudio'\n")
    (project / "node_modules").mkdir()
    found = scan_root(tmp_path, max_depth=2)
    assert any(item["name"] == "autostudio" for item in found)


def test_collector_blocks_symlink_escape(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    outside = tmp_path / "secret.md"
    outside.write_text("secret")
    (root / "README.md").write_text("hello")
    (root / "leak.md").symlink_to(outside)
    docs = collect_project_docs(str(root), roots=[str(root)])
    names = {f["name"] for f in docs["files"]}
    assert "README.md" in names
    assert "leak.md" not in names
    with pytest.raises(CollectorError):
        collect_project_docs(str(outside), roots=[str(root)])


def test_agent_token_cannot_admin_or_stop_readonly():
    agent = {"kind": "agent", "name": "hermes", "scopes": ["read"]}
    with pytest.raises(PermissionDenied):
        authorize(agent, "stop", {"management_level": "managed", "agent_policy": "allow", "start_command_validated": True})
    with pytest.raises(PermissionDenied):
        authorize({"kind": "agent", "scopes": ["admin"]}, "manage_tokens")
    authorize({"kind": "human", "scopes": ["admin"]}, "stop", {"management_level": "read_only"})


def test_settings_reject_public_bind(tmp_path):
    with pytest.raises(ValueError):
        Settings(host="0.0.0.0", data_dir=tmp_path)
