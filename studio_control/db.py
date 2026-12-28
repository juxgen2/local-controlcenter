"""Registre persistant SQLite des services."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS services (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    type TEXT NOT NULL DEFAULT 'native',          -- native | docker | compose
    cwd TEXT DEFAULT '',
    last_seen_command TEXT DEFAULT '',
    start_command TEXT DEFAULT '',
    start_command_validated INTEGER DEFAULT 0,
    virtualenv TEXT DEFAULT '',
    ports TEXT DEFAULT '[]',                       -- JSON int[] attendus
    observed_ports TEXT DEFAULT '[]',              -- JSON int[] vus au dernier scan
    url TEXT DEFAULT '',
    category TEXT DEFAULT '',
    tags TEXT DEFAULT '[]',                        -- JSON str[]
    favorite INTEGER DEFAULT 0,
    discovered INTEGER DEFAULT 0,
    last_detected REAL,
    managed_pid INTEGER,
    last_error TEXT DEFAULT '',
    last_action TEXT DEFAULT '',
    last_action_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
"""

_JSON_FIELDS = ("ports", "observed_ports", "tags")


class Registry:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute(SCHEMA)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        self.conn.commit()

    # -- helpers ---------------------------------------------------------
    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for f in _JSON_FIELDS:
            try:
                d[f] = json.loads(d.get(f) or "[]")
            except (TypeError, ValueError):
                d[f] = []
        d["favorite"] = bool(d.get("favorite"))
        d["discovered"] = bool(d.get("discovered"))
        d["start_command_validated"] = bool(d.get("start_command_validated"))
        return d

    def _dump(self, row: dict[str, Any]) -> dict[str, Any]:
        out = dict(row)
        for f in _JSON_FIELDS:
            if f in out:
                out[f] = json.dumps(out.get(f) or [])
        for flag in ("favorite", "discovered", "start_command_validated"):
            if flag in out:
                out[flag] = 1 if out.get(flag) else 0
        return out

    # -- lecture ---------------------------------------------------------
    def list_all(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM services ORDER BY favorite DESC, name COLLATE NOCASE").fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get(self, service_id: int) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM services WHERE id = ?", (service_id,)).fetchone()
        return self._row_to_dict(row) if row else None

    def get_by_key(self, key: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM services WHERE key = ?", (key,)).fetchone()
        return self._row_to_dict(row) if row else None

    # -- paramètres de l'application -------------------------------------
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = self.conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        self.conn.commit()

    # -- écriture --------------------------------------------------------
    def insert(self, row: dict[str, Any]) -> dict[str, Any]:
        now = time.time()
        row.setdefault("created_at", now)
        row.setdefault("updated_at", now)
        cols = [c for c in self._dump(row) if c != "id"]
        placeholders = ", ".join("?" for _ in cols)
        self.conn.execute(
            f"INSERT INTO services ({', '.join(cols)}) VALUES ({placeholders})",
            [self._dump(row)[c] for c in cols],
        )
        self.conn.commit()
        return self.get(self.conn.execute("SELECT last_insert_rowid()").fetchone()[0])

    def update(self, service_id: int, fields: dict[str, Any]) -> dict[str, Any] | None:
        if not fields:
            return self.get(service_id)
        fields = dict(fields)
        fields["updated_at"] = time.time()
        dumped = self._dump(fields)
        sets = ", ".join(f"{k} = ?" for k in dumped)
        self.conn.execute(
            f"UPDATE services SET {sets} WHERE id = ?",
            [*dumped.values(), service_id],
        )
        self.conn.commit()
        return self.get(service_id)

    def delete(self, service_id: int) -> bool:
        cur = self.conn.execute("DELETE FROM services WHERE id = ?", (service_id,))
        self.conn.commit()
        return cur.rowcount > 0

    def upsert_discovered(self, row: dict[str, Any]) -> dict[str, Any]:
        """Insère un service détecté, ou rafraîchit uniquement ses champs observés.

        Ne jamais écraser les champs personnalisés (nom, commande validée,
        favori, description...). Un changement de PID ne crée pas de doublon
        car l'identité repose sur `key`.
        """
        existing = self.get_by_key(row["key"])
        now = time.time()
        if existing is None:
            row = dict(row)
            row.setdefault("discovered", True)
            row.setdefault("last_detected", now)
            return self.insert(row)
        refresh = {
            "last_seen_command": row.get("last_seen_command", existing.get("last_seen_command", "")),
            "observed_ports": row.get("observed_ports", existing.get("observed_ports", [])),
            "last_detected": now,
        }
        if row.get("cwd") and not existing.get("cwd"):
            refresh["cwd"] = row["cwd"]
        if row.get("url") and not existing.get("url"):
            refresh["url"] = row["url"]
        if row.get("type") and row["type"] != existing.get("type"):
            refresh["type"] = row["type"]
        return self.update(existing["id"], refresh) or existing