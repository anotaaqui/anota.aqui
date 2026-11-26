"""Cancelamento solicitado pelo cliente no WhatsApp."""

from __future__ import annotations

import sqlite3
import unicodedata
from typing import Any, Iterable

from ..whatsapp import flow
from . import refunds

CANCEL_PHRASES = (
    "cancela o pedido",
    "cancelar o pedido",
    "pode cancelar",
    "cancela",
    "cancelar",
    "desisti do pedido",
    "nao quero mais o pedido",
    "nao quero esse pedido",
)
TERMINAL = ("delivered", "picked_up", "canceled", "refunded")


def _normalize(text: str) -> str:
    value = " ".join(str(text or "").strip().lower().split())
    return (
        unicodedata.normalize("NFKD", value)
        .encode("ascii", "ignore")
        .decode()
    )


def apply(
    conn: sqlite3.Connection,
    thread_id: str,
    texts: Iterable[str] | None,
) -> dict[str, Any] | None:
    body = [_normalize(text) for text in (texts or []) if str(text or "").strip()]
    if not any(phrase in text for text in body for phrase in CANCEL_PHRASES):
        return None
    customer = conn.execute(
        "SELECT customer_id FROM whatsapp_threads WHERE id = ?", (thread_id,)
    ).fetchone()
    if customer is None:
        return None
    order = conn.execute(
        """SELECT id, number, status, payment_status FROM orders
           WHERE customer_id = ?
             AND status NOT IN ('delivered','picked_up','canceled','refunded')
           ORDER BY created_at DESC LIMIT 1""",
        (customer["customer_id"],),
    ).fetchone()
    if order is None:
        return None
    try:
        if order["payment_status"] == "confirmed":
            result = refunds.refund_order(
                conn,
                order["id"],
                reason="cliente solicitou no WhatsApp",
                notify=False,
            )
            status = "refunded"
        else:
            result = refunds.cancel_order(
                conn,
                order["id"],
                reason="cliente solicitou no WhatsApp",
                notify=False,
            )
            status = result["status"]
    except refunds.RefundError:
        return None
    conn.execute(
        """UPDATE outbox_items SET status = 'canceled'
           WHERE order_id = ? AND status IN ('queued', 'failed')""",
        (order["id"],),
    )
    flow.start_retention(conn, thread_id)
    return {"order_id": order["id"], "number": order["number"], "status": status}
