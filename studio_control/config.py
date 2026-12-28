"""Configuration de Studio Control (variables d'environnement, valeurs par défaut)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
REPO_ROOT = Path(__file__).resolve().parent.parent


def _abs_data_dir(value: str | Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = (REPO_ROOT / path).resolve()
    return path


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 8765
    data_dir: Path = REPO_ROOT / "data"
    scan_interval: float = 5.0
    llm_address: str = "127.0.0.1:1234"
    log_max_bytes: int = 2 * 1024 * 1024
    disk_scan_interval: float = 300.0
    host_id: str = "local"

    def __post_init__(self) -> None:
        self.data_dir = _abs_data_dir(self.data_dir)
        if self.host not in LOOPBACK_HOSTS:
            raise ValueError("Studio Control n'écoute que sur localhost")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "studio-control.db"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def pidfile(self) -> Path:
        return self.data_dir / "studio-control.pid"

    @property
    def admin_secret_path(self) -> Path:
        return self.data_dir / "admin.secret"

    def ensure_dirs(self) -> None:
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.backups_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls) -> "Settings":
        port = int(os.environ.get("STUDIO_CONTROL_PORT", "8765"))
        host = os.environ.get("STUDIO_CONTROL_HOST", "127.0.0.1")
        data_dir = os.environ.get("STUDIO_CONTROL_DATA_DIR", str(REPO_ROOT / "data"))
        interval = float(os.environ.get("STUDIO_CONTROL_SCAN_INTERVAL", "5"))
        llm_address = os.environ.get("STUDIO_CONTROL_LLM_ADDRESS", "127.0.0.1:1234")
        return cls(
            host=host,
            port=port,
            data_dir=Path(data_dir),
            scan_interval=interval,
            llm_address=llm_address,
        )
