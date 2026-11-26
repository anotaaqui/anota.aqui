"""Ativação e desativação de itens do cardápio sem apagar o cadastro."""

from __future__ import annotations

import sqlite3
import time
from typing import Any


def set_item_active(
    conn: sqlite3.Connection, item_id: str, active: bool
) -> dict[str, Any]:
    item = conn.execute(
        "SELECT id, name FROM items WHERE id = ?", (item_id,)
    ).fetchone()
    if item is None:
        raise ValueError("item não encontrado")
    conn.execute(
        "UPDATE items SET active = ?, updated_at = ? WHERE id = ?",
        (1 if active else 0, int(time.time() * 1000), item_id),
    )
    return {
        "id": item["id"],
        "name": item["name"],
        "active": bool(active),
    }
