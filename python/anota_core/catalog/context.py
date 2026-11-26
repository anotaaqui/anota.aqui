"""Contexto do cardápio para a LLM e resolução de itens.

O modelo escolhe itens por ID; preços e descrições vêm sempre do banco.
"""

from __future__ import annotations

import sqlite3
from typing import Any


def menu_context(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    categories = conn.execute("SELECT id, name FROM categories ORDER BY sort").fetchall()
    menu: list[dict[str, Any]] = []
    for category in categories[:8]:
        rows = conn.execute(
            """SELECT id, name, price_cents, description, image_url
               FROM items
               WHERE category_id = ? AND active = 1
               ORDER BY sort, name""",
            (category["id"],),
        ).fetchall()
        items = [
            {
                "id": row["id"],
                "name": row["name"],
                "price_cents": row["price_cents"],
                "description": (row["description"] or "")[:180],
                "image": bool(row["image_url"]),
            }
            for row in rows[:14]
        ]
        if items:
            menu.append({"category": category["name"], "items": items})
    return menu


def items_by_ids(conn: sqlite3.Connection, item_ids: list[str]) -> list[dict[str, Any]]:
    ids = [str(item) for item in item_ids if str(item).strip()][:12]
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"""SELECT i.id, i.name, i.price_cents, i.description, i.image_url,
                   i.image_path, i.active, i.station_id, c.name AS category
            FROM items i JOIN categories c ON c.id = i.category_id
            WHERE i.id IN ({placeholders})""",
        ids,
    ).fetchall()
    order = {item_id: index for index, item_id in enumerate(ids)}
    items = [dict(row) for row in rows]
    items.sort(key=lambda item: order.get(item["id"], 999))
    return items
