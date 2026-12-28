"""Graphe de dépendances simple, sans arrêt en cascade."""

from __future__ import annotations

from .db import Registry


def list_dependencies(registry: Registry, service_id: int) -> dict:
    with registry.lock:
        direct = registry.conn.execute(
            "SELECT * FROM dependencies WHERE service_id = ?", (service_id,)
        ).fetchall()
        reverse = registry.conn.execute(
            "SELECT * FROM dependencies WHERE depends_on_id = ?", (service_id,)
        ).fetchall()
    return {
        "direct": [dict(r) for r in direct],
        "reverse": [dict(r) for r in reverse],
    }


def add_dependency(registry: Registry, service_id: int, depends_on_id: int, kind: str = "required", status: str = "validated") -> None:
    if service_id == depends_on_id:
        raise ValueError("un service ne peut pas dépendre de lui-même")
    if _creates_cycle(registry, service_id, depends_on_id):
        raise ValueError("cycle de dépendances détecté")
    registry._execute(
        "INSERT OR REPLACE INTO dependencies (service_id, depends_on_id, kind, status) VALUES (?, ?, ?, ?)",
        (service_id, depends_on_id, kind, status),
    )


def _creates_cycle(registry: Registry, service_id: int, depends_on_id: int) -> bool:
    stack = [depends_on_id]
    seen = set()
    while stack:
        current = stack.pop()
        if current == service_id:
            return True
        if current in seen:
            continue
        seen.add(current)
        with registry.lock:
            rows = registry.conn.execute(
                "SELECT depends_on_id FROM dependencies WHERE service_id = ?", (current,)
            ).fetchall()
        stack.extend(r["depends_on_id"] for r in rows)
    return False


def stop_impact(registry: Registry, service_id: int) -> list[int]:
    return [row["service_id"] for row in list_dependencies(registry, service_id)["reverse"]]
