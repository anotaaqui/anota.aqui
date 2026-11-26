"""Caminhos locais do produto."""

from __future__ import annotations

import os
from pathlib import Path


def resolve_db_path() -> Path:
    explicit = os.environ.get("ANOTA_DB")
    if explicit and explicit.strip():
        return Path(explicit)

    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "anota.aqui" / "anota.sqlite"


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
