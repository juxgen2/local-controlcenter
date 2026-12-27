"""Point d'entrée : lance le serveur web Studio Control."""

from __future__ import annotations

import os
import sys

import uvicorn

from .config import Settings
from .web import create_app


def main() -> None:
    settings = Settings.from_env()
    settings.ensure_dirs()
    with open(settings.pidfile, "w") as fh:
        fh.write(str(os.getpid()))
    print(f"Studio Control → http://{settings.host}:{settings.port}")
    try:
        uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="info")
    finally:
        try:
            settings.pidfile.unlink(missing_ok=True)
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())