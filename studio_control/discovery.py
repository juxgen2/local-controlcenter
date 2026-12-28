"""Découverte disque des projets et rapprochement."""

from __future__ import annotations

import os
from pathlib import Path

from .db import Registry
from .identity import slugify

MARKERS = (
    "pyproject.toml", "package.json", "Cargo.toml", "go.mod", "Makefile",
    "Procfile", "docker-compose.yml", "compose.yaml", "README.md", "AGENTS.md",
)
DEFAULT_EXCLUDES = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".mypy_cache",
    ".pytest_cache", "dist", "build", ".tox", "Library", "Caches",
}


def _is_excluded(path: Path, excludes: set[str]) -> bool:
    return any(part in excludes for part in path.parts)


def scan_root(root: Path, max_depth: int = 3, excludes: list[str] | None = None) -> list[dict]:
    root = root.expanduser().resolve()
    if not root.is_dir():
        return []
    blocked = set(DEFAULT_EXCLUDES) | set(excludes or [])
    found: list[dict] = []
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        rel = current.relative_to(root)
        depth = 0 if str(rel) == "." else len(rel.parts)
        dirnames[:] = [d for d in dirnames if d not in blocked and not d.startswith(".")]
        if depth > max_depth:
            dirnames[:] = []
            continue
        if _is_excluded(current, blocked):
            continue
        markers = [m for m in MARKERS if m in filenames]
        if not markers:
            continue
        found.append({
            "path": str(current),
            "name": current.name,
            "slug": slugify(current.name),
            "markers": markers,
        })
        dirnames[:] = []
    return found


def scan_configured_roots(registry: Registry) -> list[dict]:
    projects = []
    for root in registry.list_roots():
        if not root.get("enabled"):
            continue
        projects.extend(scan_root(Path(root["path"]), root.get("max_depth") or 3, root.get("excludes") or []))
    return projects


def register_disk_projects(registry: Registry, discovered: list[dict] | None = None) -> int:
    items = discovered if discovered is not None else scan_configured_roots(registry)
    created = 0
    existing_paths = {p.get("path") for p in registry.list_projects()}
    now_projects = {p.get("path"): p for p in registry.list_projects()}
    for item in items:
        path = item["path"]
        if path in existing_paths or path in now_projects:
            continue
        registry.ensure_project_for_service({
            "cwd": path,
            "name": item["name"],
            "type": "native",
        })
        created += 1
        existing_paths.add(path)
    return created


def reconcile(registry: Registry) -> None:
    projects = registry.list_projects()
    by_path = {p.get("path"): p for p in projects if p.get("path")}
    for service in registry.list_all():
        cwd = service.get("cwd") or ""
        project = by_path.get(cwd)
        if not project and cwd:
            for path, candidate in by_path.items():
                if path and (cwd == path or cwd.startswith(path.rstrip("/") + "/")):
                    project = candidate
                    break
        if not project:
            project = registry.ensure_project_for_service(service)
        if project and service.get("project_id") != project["id"]:
            registry.update(service["id"], {"project_id": project["id"], "confidence": 0.8 if cwd else 0.4})
