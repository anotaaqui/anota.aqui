"""Captura o endereço quando o cliente responde no WhatsApp."""

from __future__ import annotations

import sqlite3
from typing import Any, Iterable

from . import address as order_address
from .address_parse import parse_address

TERMINAL_STATUSES = ("delivered", "picked_up", "canceled", "refunded")


def apply(
    conn: sqlite3.Connection,
    thread_id: str,
    texts: Iterable[str] | None,
) -> dict[str, Any] | None:
    body = [str(text or "").strip() for text in (texts or []) if str(text or "").strip()]
    if not body:
        return None
    customer = conn.execute(
        "SELECT customer_id FROM whatsapp_threads WHERE id = ?", (thread_id,)
    ).fetchone()
    if customer is None:
        return None
    order = conn.execute(
        """SELECT id, number, address_id FROM orders
           WHERE customer_id = ?
             AND status NOT IN ('delivered','picked_up','canceled','refunded')
           ORDER BY created_at DESC LIMIT 1""",
        (customer["customer_id"],),
    ).fetchone()
    if order is None or order["address_id"]:
        return None
    parsed = parse_address(body)
    if parsed is None:
        return None
    try:
        saved = order_address.set_address(
            conn, order["id"], parsed, actor_ref="cliente:whatsapp"
        )
    except order_address.AddressError:
        return None
    return {
        "order_id": order["id"],
        "number": order["number"],
        "address": saved,
    }
