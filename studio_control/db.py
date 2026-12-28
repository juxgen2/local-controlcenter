"""Registre persistant SQLite, migrations versionnées et backup WAL."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from .identity import slugify

V1_SCHEMA = """
CREATE TABLE IF NOT EXISTS services (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    type TEXT NOT NULL DEFAULT 'native',
    cwd TEXT DEFAULT '',
    last_seen_command TEXT DEFAULT '',
    start_command TEXT DEFAULT '',
    start_command_validated INTEGER DEFAULT 0,
    virtualenv TEXT DEFAULT '',
    ports TEXT DEFAULT '[]',
    observed_ports TEXT DEFAULT '[]',
    url TEXT DEFAULT '',
    category TEXT DEFAULT '',
    tags TEXT DEFAULT '[]',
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
CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

MIGRATIONS: list[tuple[int, str, str]] = [
    (1, "v1_baseline", V1_SCHEMA),
    (2, "v2_inventory", """
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            stable_id TEXT UNIQUE NOT NULL,
            slug TEXT NOT NULL,
            name TEXT NOT NULL,
            short_description TEXT DEFAULT '',
            description TEXT DEFAULT '',
            path TEXT DEFAULT '',
            category TEXT DEFAULT '',
            tags TEXT DEFAULT '[]',
            icon TEXT DEFAULT '',
            favorite INTEGER DEFAULT 0,
            analysis_status TEXT DEFAULT 'unanalyzed',
            last_analysis_at REAL,
            docs_fingerprint TEXT DEFAULT '',
            host_id TEXT DEFAULT 'local',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS endpoints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_id INTEGER NOT NULL,
            address TEXT DEFAULT '127.0.0.1',
            port INTEGER,
            protocol TEXT DEFAULT 'tcp',
            url TEXT DEFAULT '',
            kind TEXT DEFAULT 'http',
            last_seen REAL
        );
        CREATE TABLE IF NOT EXISTS process_observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_id INTEGER NOT NULL,
            pid INTEGER,
            ppid INTEGER,
            create_time REAL,
            fingerprint TEXT DEFAULT '',
            cpu REAL,
            rss INTEGER,
            observed_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS discovery_roots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            path TEXT UNIQUE NOT NULL,
            enabled INTEGER DEFAULT 1,
            max_depth INTEGER DEFAULT 3,
            excludes TEXT DEFAULT '[]',
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            payload TEXT DEFAULT '{}',
            status TEXT DEFAULT 'queued',
            error TEXT DEFAULT '',
            created_at REAL NOT NULL,
            started_at REAL,
            finished_at REAL
        );
        CREATE TABLE IF NOT EXISTS ai_analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            status TEXT NOT NULL,
            model TEXT DEFAULT '',
            prompt_version TEXT DEFAULT '',
            schema_version TEXT DEFAULT '',
            docs_fingerprint TEXT DEFAULT '',
            result_json TEXT DEFAULT '',
            error TEXT DEFAULT '',
            tokens_in INTEGER,
            tokens_out INTEGER,
            created_at REAL NOT NULL,
            finished_at REAL
        );
        CREATE TABLE IF NOT EXISTS ai_suggestions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER,
            service_id INTEGER,
            kind TEXT NOT NULL,
            payload TEXT DEFAULT '{}',
            status TEXT DEFAULT 'pending',
            confidence REAL,
            created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS operations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_id INTEGER,
            action TEXT NOT NULL,
            status TEXT DEFAULT 'requested',
            actor TEXT DEFAULT 'human',
            origin TEXT DEFAULT 'ui',
            error TEXT DEFAULT '',
            created_at REAL NOT NULL,
            finished_at REAL
        );
        CREATE TABLE IF NOT EXISTS audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            at REAL NOT NULL,
            actor TEXT NOT NULL,
            origin TEXT NOT NULL,
            integration TEXT DEFAULT '',
            service_id INTEGER,
            action TEXT NOT NULL,
            permission TEXT DEFAULT '',
            result TEXT NOT NULL,
            duration_ms INTEGER,
            before_state TEXT DEFAULT '',
            after_state TEXT DEFAULT '',
            error TEXT DEFAULT '',
            correlation_id TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS api_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            token_hash TEXT NOT NULL,
            scopes TEXT DEFAULT '[]',
            created_at REAL NOT NULL,
            last_used_at REAL,
            revoked INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS human_sessions (
            id TEXT PRIMARY KEY,
            created_at REAL NOT NULL,
            expires_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS dependencies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_id INTEGER NOT NULL,
            depends_on_id INTEGER NOT NULL,
            kind TEXT DEFAULT 'required',
            status TEXT DEFAULT 'suggested',
            UNIQUE(service_id, depends_on_id)
        );
        CREATE TABLE IF NOT EXISTS health_results (
            service_id INTEGER PRIMARY KEY,
            runtime_status TEXT DEFAULT 'unknown',
            health_status TEXT DEFAULT 'unknown',
            detail TEXT DEFAULT '',
            checked_at REAL
        );
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT DEFAULT '',
            service_id INTEGER,
            created_at REAL NOT NULL,
            read INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS worker_leases (
            name TEXT PRIMARY KEY,
            owner TEXT NOT NULL,
            heartbeat REAL NOT NULL
        );
    """),
]

SERVICE_V2_COLUMNS = {
    "stable_id": "TEXT DEFAULT ''",
    "project_id": "INTEGER",
    "slug": "TEXT DEFAULT ''",
    "short_description": "TEXT DEFAULT ''",
    "management_level": "TEXT DEFAULT 'read_only'",
    "agent_policy": "TEXT DEFAULT 'deny'",
    "identity_fingerprint": "TEXT DEFAULT ''",
    "last_pid": "INTEGER",
    "last_create_time": "REAL",
    "analysis_status": "TEXT DEFAULT 'unanalyzed'",
    "provenance": "TEXT DEFAULT 'observed'",
    "confidence": "REAL DEFAULT 0",
    "health_status": "TEXT DEFAULT 'unknown'",
    "runtime_status": "TEXT DEFAULT 'unknown'",
    "auto_restart": "TEXT DEFAULT 'disabled'",
    "host_id": "TEXT DEFAULT 'local'",
    "manual_fields": "TEXT DEFAULT '[]'",
    "kind": "TEXT DEFAULT 'service'",
}

_JSON_FIELDS = ("ports", "observed_ports", "tags", "manual_fields")
_SERVICE_COLUMNS = {
    "id", "key", "name", "description", "type", "cwd", "last_seen_command", "start_command",
    "start_command_validated", "virtualenv", "ports", "observed_ports", "url", "category", "tags",
    "favorite", "discovered", "last_detected", "managed_pid", "last_error", "last_action",
    "last_action_at", "created_at", "updated_at", *SERVICE_V2_COLUMNS,
}


def backup_database(db_path: Path, backups_dir: Path) -> Path | None:
    if not db_path.exists():
        return None
    backups_dir.mkdir(parents=True, exist_ok=True)
    dest = backups_dir / f"studio-control-{int(time.time())}.db"
    source = sqlite3.connect(db_path)
    target = sqlite3.connect(dest)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    return dest


class Registry:
    def __init__(self, db_path: Path, backups_dir: Path | None = None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.backups_dir = Path(backups_dir) if backups_dir else self.db_path.parent / "backups"
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def close(self) -> None:
        with self.lock:
            self.conn.close()

    def _migrate(self) -> None:
        with self.lock:
            self.conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at REAL NOT NULL)"
            )
            applied = {row["version"] for row in self.conn.execute("SELECT version FROM schema_migrations")}
            pending = [m for m in MIGRATIONS if m[0] not in applied]
            if pending and self.db_path.exists() and self.db_path.stat().st_size > 0 and 2 in {m[0] for m in pending}:
                backup_database(self.db_path, self.backups_dir)
            for version, name, sql in MIGRATIONS:
                if version in applied:
                    continue
                self.conn.executescript(sql)
                if version == 2:
                    self._ensure_service_columns()
                    self._backfill_inventory()
                self.conn.execute(
                    "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                    (version, name, time.time()),
                )
            self._ensure_service_columns()
            self.conn.commit()

    def _ensure_service_columns(self) -> None:
        existing = {row["name"] for row in self.conn.execute("PRAGMA table_info(services)")}
        for column, decl in SERVICE_V2_COLUMNS.items():
            if column not in existing:
                self.conn.execute(f"ALTER TABLE services ADD COLUMN {column} {decl}")

    def _backfill_inventory(self) -> None:
        now = time.time()
        rows = self.conn.execute("SELECT * FROM services").fetchall()
        for row in rows:
            item = dict(row)
            stable = item.get("stable_id") or item["key"]
            slug = item.get("slug") or slugify(item["name"])
            self.conn.execute(
                "UPDATE services SET stable_id = ?, slug = ?, host_id = COALESCE(NULLIF(host_id, ''), 'local'), "
                "management_level = COALESCE(NULLIF(management_level, ''), 'read_only'), "
                "agent_policy = COALESCE(NULLIF(agent_policy, ''), 'deny') WHERE id = ?",
                (stable, slug, item["id"]),
            )
            project_id = item.get("project_id")
            if project_id:
                continue
            project = self._project_for_service(item, now)
            if project:
                self.conn.execute("UPDATE services SET project_id = ? WHERE id = ?", (project["id"], item["id"]))

    def _project_for_service(self, item: dict[str, Any], now: float) -> dict[str, Any] | None:
        path = item.get("cwd") or ""
        name = Path(path).name if path and path not in {"/", "/private/tmp", "/tmp"} else ""
        if item.get("type") == "compose":
            name = item.get("name") or name
            path = item.get("cwd") or path
        if item.get("type") == "docker" and item.get("cwd"):
            name = Path(item["cwd"]).name
        if not name:
            name = "Non classé"
            path = path or ""
        stable = f"project:{slugify(name)}:{slugify(path or name)}"
        existing = self.conn.execute("SELECT * FROM projects WHERE stable_id = ?", (stable,)).fetchone()
        if existing:
            return dict(existing)
        self.conn.execute(
            "INSERT INTO projects (stable_id, slug, name, path, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (stable, slugify(name), name, path, now, now),
        )
        row = self.conn.execute("SELECT * FROM projects WHERE stable_id = ?", (stable,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for f in _JSON_FIELDS:
            if f not in d:
                continue
            try:
                d[f] = json.loads(d.get(f) or "[]")
            except (TypeError, ValueError):
                d[f] = []
        for flag in ("favorite", "discovered", "start_command_validated"):
            if flag in d:
                d[flag] = bool(d.get(flag))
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

    def _execute(self, sql: str, params: tuple | list = ()) -> sqlite3.Cursor:
        with self.lock:
            cur = self.conn.execute(sql, params)
            self.conn.commit()
            return cur

    def list_all(self) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM services ORDER BY favorite DESC, name COLLATE NOCASE").fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get(self, service_id: int) -> dict[str, Any] | None:
        with self.lock:
            row = self.conn.execute("SELECT * FROM services WHERE id = ?", (service_id,)).fetchone()
        return self._row_to_dict(row) if row else None

    def get_by_key(self, key: str) -> dict[str, Any] | None:
        with self.lock:
            row = self.conn.execute("SELECT * FROM services WHERE key = ?", (key,)).fetchone()
        return self._row_to_dict(row) if row else None

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        with self.lock:
            row = self.conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self._execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    def insert(self, row: dict[str, Any]) -> dict[str, Any]:
        now = time.time()
        row = dict(row)
        row.setdefault("created_at", now)
        row.setdefault("updated_at", now)
        row.setdefault("stable_id", row.get("key", ""))
        row.setdefault("slug", slugify(row.get("name", "")))
        row.setdefault("management_level", "read_only")
        row.setdefault("agent_policy", "deny")
        row.setdefault("host_id", "local")
        dumped = self._dump(row)
        cols = [c for c in dumped if c != "id" and c in _SERVICE_COLUMNS]
        placeholders = ", ".join("?" for _ in cols)
        with self.lock:
            self.conn.execute(
                f"INSERT INTO services ({', '.join(cols)}) VALUES ({placeholders})",
                [dumped[c] for c in cols],
            )
            self.conn.commit()
            new_id = self.conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        created = self.get(new_id)
        if created and not created.get("project_id"):
            project = self.ensure_project_for_service(created)
            if project:
                self.update(created["id"], {"project_id": project["id"]})
                created = self.get(created["id"])
        return created

    def update(self, service_id: int, fields: dict[str, Any]) -> dict[str, Any] | None:
        if not fields:
            return self.get(service_id)
        fields = dict(fields)
        fields["updated_at"] = time.time()
        dumped = self._dump(fields)
        cols = [k for k in dumped if k in _SERVICE_COLUMNS and k != "id"]
        if not cols:
            return self.get(service_id)
        sets = ", ".join(f"{k} = ?" for k in cols)
        with self.lock:
            self.conn.execute(
                f"UPDATE services SET {sets} WHERE id = ?",
                [*[dumped[k] for k in cols], service_id],
            )
            self.conn.commit()
        return self.get(service_id)

    def delete(self, service_id: int) -> bool:
        with self.lock:
            cur = self.conn.execute("DELETE FROM services WHERE id = ?", (service_id,))
            self.conn.commit()
            return cur.rowcount > 0

    def upsert_discovered(self, row: dict[str, Any]) -> dict[str, Any]:
        existing = self.get_by_key(row["key"])
        now = time.time()
        if existing is None:
            row = dict(row)
            row.setdefault("discovered", True)
            row.setdefault("last_detected", now)
            row.setdefault("management_level", "read_only")
            row.setdefault("agent_policy", "deny")
            return self.insert(row)
        refresh = {
            "last_seen_command": row.get("last_seen_command", existing.get("last_seen_command", "")),
            "observed_ports": row.get("observed_ports", existing.get("observed_ports", [])),
            "last_detected": now,
        }
        for field in ("identity_fingerprint", "last_pid", "last_create_time", "kind"):
            if row.get(field) not in (None, ""):
                refresh[field] = row[field]
        if row.get("cwd") and not existing.get("cwd"):
            refresh["cwd"] = row["cwd"]
        if row.get("url") and not existing.get("url"):
            refresh["url"] = row["url"]
        if row.get("type") and row["type"] != existing.get("type"):
            refresh["type"] = row["type"]
        if row.get("name") and existing.get("discovered") and existing.get("name") in {existing.get("name")} :
            if existing.get("provenance") != "manual" and not existing.get("description"):
                if row.get("name") and existing.get("name") in {row.get("name"), existing.get("name")}:
                    pass
        updated = self.update(existing["id"], refresh) or existing
        if not updated.get("project_id"):
            project = self.ensure_project_for_service(updated)
            if project:
                updated = self.update(updated["id"], {"project_id": project["id"]}) or updated
        return updated

    def list_projects(self) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM projects ORDER BY favorite DESC, name COLLATE NOCASE").fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["favorite"] = bool(item.get("favorite"))
            try:
                item["tags"] = json.loads(item.get("tags") or "[]")
            except (TypeError, ValueError):
                item["tags"] = []
            out.append(item)
        return out

    def get_project(self, project_id: int) -> dict[str, Any] | None:
        with self.lock:
            row = self.conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        item["favorite"] = bool(item.get("favorite"))
        try:
            item["tags"] = json.loads(item.get("tags") or "[]")
        except (TypeError, ValueError):
            item["tags"] = []
        return item

    def update_project(self, project_id: int, fields: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {"name", "slug", "short_description", "description", "path", "category", "tags", "icon",
                   "favorite", "analysis_status", "last_analysis_at", "docs_fingerprint"}
        payload = {k: v for k, v in fields.items() if k in allowed}
        if "tags" in payload:
            payload["tags"] = json.dumps(payload["tags"] or [])
        if "favorite" in payload:
            payload["favorite"] = 1 if payload["favorite"] else 0
        if not payload:
            return self.get_project(project_id)
        payload["updated_at"] = time.time()
        sets = ", ".join(f"{k} = ?" for k in payload)
        self._execute(f"UPDATE projects SET {sets} WHERE id = ?", [*payload.values(), project_id])
        return self.get_project(project_id)

    def ensure_project_for_service(self, item: dict[str, Any]) -> dict[str, Any] | None:
        with self.lock:
            project = self._project_for_service(item, time.time())
            self.conn.commit()
            return project

    def list_roots(self) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM discovery_roots ORDER BY path").fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["enabled"] = bool(item.get("enabled"))
            try:
                item["excludes"] = json.loads(item.get("excludes") or "[]")
            except (TypeError, ValueError):
                item["excludes"] = []
            out.append(item)
        return out

    def upsert_root(self, path: str, enabled: bool = True, max_depth: int = 3, excludes: list[str] | None = None) -> dict[str, Any]:
        now = time.time()
        self._execute(
            "INSERT INTO discovery_roots (path, enabled, max_depth, excludes, created_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(path) DO UPDATE SET enabled = excluded.enabled, max_depth = excluded.max_depth, excludes = excluded.excludes",
            (path, 1 if enabled else 0, max_depth, json.dumps(excludes or []), now),
        )
        return next(r for r in self.list_roots() if r["path"] == path)

    def delete_root(self, root_id: int) -> bool:
        with self.lock:
            cur = self.conn.execute("DELETE FROM discovery_roots WHERE id = ?", (root_id,))
            self.conn.commit()
            return cur.rowcount > 0

    def enqueue_job(self, kind: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        now = time.time()
        with self.lock:
            self.conn.execute(
                "INSERT INTO jobs (kind, payload, status, created_at) VALUES (?, ?, 'queued', ?)",
                (kind, json.dumps(payload or {}), now),
            )
            self.conn.commit()
            job_id = self.conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            row = self.conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row)

    def claim_job(self) -> dict[str, Any] | None:
        with self.lock:
            row = self.conn.execute(
                "SELECT * FROM jobs WHERE status = 'queued' ORDER BY id LIMIT 1"
            ).fetchone()
            if not row:
                return None
            self.conn.execute(
                "UPDATE jobs SET status = 'running', started_at = ? WHERE id = ? AND status = 'queued'",
                (time.time(), row["id"]),
            )
            self.conn.commit()
            claimed = self.conn.execute("SELECT * FROM jobs WHERE id = ?", (row["id"],)).fetchone()
        return dict(claimed) if claimed and claimed["status"] == "running" else None

    def finish_job(self, job_id: int, status: str, error: str = "") -> None:
        self._execute(
            "UPDATE jobs SET status = ?, error = ?, finished_at = ? WHERE id = ?",
            (status, error, time.time(), job_id),
        )

    def recover_jobs(self) -> None:
        self._execute("UPDATE jobs SET status = 'queued', started_at = NULL WHERE status = 'running'")

    def list_jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def add_audit(self, **event: Any) -> None:
        self._execute(
            "INSERT INTO audit_events (at, actor, origin, integration, service_id, action, permission, result, "
            "duration_ms, before_state, after_state, error, correlation_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                event.get("at", time.time()), event.get("actor", "human"), event.get("origin", "ui"),
                event.get("integration", ""), event.get("service_id"), event.get("action", ""),
                event.get("permission", ""), event.get("result", ""), event.get("duration_ms"),
                event.get("before_state", ""), event.get("after_state", ""), event.get("error", ""),
                event.get("correlation_id", ""),
            ),
        )

    def list_audit(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute("SELECT * FROM audit_events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def schema_version(self) -> int:
        with self.lock:
            row = self.conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
        return int(row["v"] or 0)
