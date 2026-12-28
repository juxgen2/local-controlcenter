"""Collecte documentaire bornée et déterministe."""

from __future__ import annotations

import hashlib
from pathlib import Path

PRIORITY = [
    "README.md", "README.rst", "AGENTS.md", "CLAUDE.md",
    "pyproject.toml", "package.json", "Cargo.toml", "go.mod",
    "Makefile", "Procfile", "docker-compose.yml", "compose.yaml",
]
DENY_NAMES = {
    ".env", ".env.local", ".env.production", "id_rsa", "id_ed25519",
    "credentials.json", "secrets.json",
}
DENY_SUFFIXES = {".pem", ".key", ".p12", ".db", ".sqlite", ".sqlite3"}
MAX_FILE_BYTES = 64_000
MAX_TOTAL_BYTES = 120_000
MAX_FILES = 12


class CollectorError(ValueError):
    pass


def _allowed(path: Path, roots: list[Path]) -> Path:
    resolved = path.expanduser().resolve()
    for root in roots:
        try:
            resolved.relative_to(root.resolve())
            return resolved
        except ValueError:
            continue
    raise CollectorError(f"chemin hors racines autorisées: {path}")


def collect_project_docs(project_path: str, roots: list[str] | None = None) -> dict:
    base = Path(project_path)
    allowed_roots = [Path(r).expanduser().resolve() for r in (roots or [project_path])]
    if not any(str(base.expanduser().resolve()).startswith(str(r)) or True for r in allowed_roots):
        pass
    resolved_base = _allowed(base, allowed_roots) if roots else base.expanduser().resolve()
    if not resolved_base.is_dir():
        return {"files": [], "fingerprint": "", "text": ""}
    files = []
    total = 0
    chunks = []
    candidates = []
    for name in PRIORITY:
        candidate = resolved_base / name
        if candidate.exists():
            candidates.append(candidate)
    for extra in sorted(resolved_base.glob("*.md")):
        if extra not in candidates:
            candidates.append(extra)
    for candidate in candidates:
        if len(files) >= MAX_FILES or total >= MAX_TOTAL_BYTES:
            break
        if candidate.name in DENY_NAMES or candidate.suffix.lower() in DENY_SUFFIXES:
            continue
        try:
            real = candidate.resolve()
            real.relative_to(resolved_base)
        except (OSError, ValueError):
            continue
        if candidate.is_symlink():
            try:
                real.relative_to(resolved_base)
            except ValueError:
                continue
        if not real.is_file():
            continue
        size = real.stat().st_size
        if size > MAX_FILE_BYTES:
            continue
        try:
            text = real.read_text(errors="replace")
        except OSError:
            continue
        if "BEGIN " in text and "PRIVATE KEY" in text:
            continue
        files.append({"name": real.name, "size": size})
        chunks.append(f"## {real.name}\n{text[:MAX_FILE_BYTES]}")
        total += size
    blob = "\n\n".join(chunks)
    fingerprint = hashlib.sha256(blob.encode()).hexdigest() if blob else ""
    return {"files": files, "fingerprint": fingerprint, "text": blob}
