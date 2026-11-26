"""Estimativa de entrega a partir da confirmação do pedido."""

from __future__ import annotations

import sqlite3
import time
from typing import Any

from ..kitchen.settings import get_delivery_estimate_minutes
from .repo import get_order

CLOSED_STATUSES = ("delivered", "picked_up", "canceled", "refunded")
START_STATUSES = ("paid_confirmed", "dispatched", "in_production")


def delivery_estimate(
    conn: sqlite3.Connection, order_id: str
) -> dict[str, Any] | None:
    order = get_order(conn, order_id)
    if order is None:
        return None
    start = None
    for event in conn.execute(
        """SELECT to_status, ts FROM order_events
           WHERE order_id = ? AND to_status IN ('paid_confirmed','dispatched','in_production')
           ORDER BY ts""",
        (order_id,),
    ):
        if event["to_status"] in START_STATUSES:
            start = int(event["ts"])
            break
    if start is None:
        start = int(order["created_at"])
    now = int(time.time() * 1000)
    elapsed = max(0.0, round((now - start) / 60_000, 1))
    estimate = get_delivery_estimate_minutes(conn)
    closed = order["status"] in CLOSED_STATUSES
    remaining = 0.0 if closed else max(0.0, round(estimate - elapsed, 1))
    if closed:
        label = "Pedido já finalizado."
    elif remaining > 0:
        label = f"Previsão: cerca de {int(remaining)} min."
    else:
        label = "Previsão: a qualquer momento."
    return {
        "estimate_minutes": estimate,
        "elapsed_minutes": elapsed,
        "remaining_minutes": remaining,
        "closed": closed,
        "label": label,
    }
