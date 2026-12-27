import json
import subprocess

import pytest

from studio_control import docker as docker_mod

CONTAINER_JSON = json.dumps({
    "ID": "abc123", "Names": "/web", "Image": "nginx:latest", "Status": "Up 2 hours",
    "State": "running", "CreatedAt": "2026-12-27 10:00:00 +0100 CET",
    "Ports": "80/tcp, 0.0.0.0:8080->80/tcp, :::8080->80/tcp",
    "Labels": json.dumps({
        "com.docker.compose.project": "mysite",
        "com.docker.compose.project.working_dir": "/Users/alice/site",
        "com.docker.compose.project.config_files": "/Users/alice/site/docker-compose.yml",
    }),
})


def test_parse_container():
    c = docker_mod.parse_container(CONTAINER_JSON)
    assert c["name"] == "web"
    assert c["ports"] == [8080]
    assert c["project"] == "mysite"
    assert c["running"] is True
    assert c["compose_working_dir"] == "/Users/alice/site"


def test_parse_container_invalid():
    assert docker_mod.parse_container("not json") is None


def test_parse_host_ports():
    assert docker_mod.parse_host_ports("0.0.0.0:3000->3000/tcp") == [3000]
    assert docker_mod.parse_host_ports("") == []


def test_docker_available_cli_missing(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError("docker")
    monkeypatch.setattr(docker_mod, "_run", boom)
    info = docker_mod.docker_available()
    assert info["available"] is False


def test_list_containers_daemon_down(monkeypatch):
    def fake_run(args, timeout=10):
        if args[0] == "info":
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="daemon down")
        raise AssertionError("ps ne doit pas être appelé")
    monkeypatch.setattr(docker_mod, "_run", fake_run)
    result = docker_mod.list_containers()
    assert result["available"] is False
    assert result["containers"] == []