"""Configuration de Studio Control (variables d'environnement, valeurs par défaut)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 8765
    data_dir: Path = Path("data")
    scan_interval: float = 5.0
    llm_address: str = "127.0.0.1:1234"
    log_max_bytes: int = 2 * 1024 * 1024  # plafond d'un fichier de log géré

    @property
    def db_path(self) -> Path:
        return self.data_dir / "studio-control.db"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def pidfile(self) -> Path:
        return self.data_dir / "studio-control.pid"

    def ensure_dirs(self) -> None:
        self.logs_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls) -> "Settings":
        port = int(os.environ.get("STUDIO_CONTROL_PORT", "8765"))
        host = os.environ.get("STUDIO_CONTROL_HOST", "127.0.0.1")
        data_dir = Path(os.environ.get("STUDIO_CONTROL_DATA_DIR", "data")).expanduser()
        interval = float(os.environ.get("STUDIO_CONTROL_SCAN_INTERVAL", "5"))
        llm_address = os.environ.get("STUDIO_CONTROL_LLM_ADDRESS", "127.0.0.1:1234")
        return cls(host=host, port=port, data_dir=data_dir, scan_interval=interval, llm_address=llm_address)


settings = Settings.from_env()