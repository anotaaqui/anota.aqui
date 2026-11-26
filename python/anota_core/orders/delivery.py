"""Pedido com pagamento na entrega (fatura).

O pedido entra na cozinha sem marcar o pagamento como recebido. A fatura é
confirmada quando o operador confirma a entrega/retirada.
"""

from __future__ import annotations

import sqlite3
import time
from typing import Any

from ..db import transaction
from ..ids import uuid7
from .repo import get_order, transition_order

DELIVERY_METHODS = ("cash", "card")
ACTIVE_STATUSES = ("in_production", "ready", "out_for_delivery", "delivered", "picked_up")
SETTLE_STATUSES = ("delivered", "picked_up")


class DeliveryPaymentError(RuntimeError):
    pass


def _now() -> int:
    return int(time.time() * 1000)


def start_production(conn: sqlite3.Connection, order_id: str, *, actor_ref: str = "pagamento na entrega") -> dict[str, Any]:
    order = get_order(conn, order_id)
    if order is None:
        raise DeliveryPaymentError("pedido não encontrado")
    status = order["status"]
    if status in ("draft", "quoted"):
        if status == "draft":
            transition_order(conn, order_id, "quoted", actor="system", actor_ref=actor_ref)
        transition_order(conn, order_id, "awaiting_payment", actor="system", actor_ref=actor_ref)
        order = get_order(conn, order_id)
        status = order["status"] if order else status

    if status == "awaiting_payment":
        now = _now()
        with transaction(conn):
            conn.execute(
                "UPDATE orders SET status = 'in_production', updated_at = ? WHERE id = ?",
                (now, order_id),
            )
            conn.execute(
                """INSERT INTO order_events
                   (id, order_id, from_status, to_status, actor, actor_ref, run_id, ts, meta_json)
                   VALUES (?, ?, 'awaiting_payment', 'in_production', 'human', ?, NULL, ?, ?)""",
                (uuid7(now), order_id, actor_ref, now, '{"payment":"delivery"}'),
            )
        order = get_order(conn, order_id)
    elif status == "paid_confirmed":
        transition_order(conn, order_id, "dispatched", actor="human", actor_ref=actor_ref)
        order = transition_order(conn, order_id, "in_production", actor="human", actor_ref=actor_ref)
    elif status not in ACTIVE_STATUSES:
        raise DeliveryPaymentError(f"pedido em {status} não entra em produção")

    if order is None:
        raise DeliveryPaymentError("pedido não encontrado após iniciar produção")
    return order


def settle(
    conn: sqlite3.Connection,
    order_id: str,
    *,
    actor_ref: str = "entrega confirmada",
) -> dict[str, Any]:
    order = get_order(conn, order_id)
    if order is None:
        raise DeliveryPaymentError("pedido não encontrado")
    if order["payment_status"] == "confirmed":
        return order
    if order["payment_status"] != "pending":
        raise DeliveryPaymentError("pagamento não está pendente")
    if order["payment_method"] not in DELIVERY_METHODS:
        raise DeliveryPaymentError("pedido não é pagamento na entrega")
    if order["status"] not in SETTLE_STATUSES:
        raise DeliveryPaymentError("pagamento na entrega só é confirmado ao marcar como entregue")

    now = _now()
    amount = int(order["total_cents"])
    with transaction(conn):
        conn.execute(
            """INSERT INTO payments
               (id, order_id, method, amount_cents, status, confirmed_by, evidence_ref, created_at, confirmed_at)
               VALUES (?, ?, ?, ?, 'confirmed', ?, ?, ?, ?)""",
            (uuid7(now), order_id, order["payment_method"], amount, actor_ref, "entrega confirmada", now, now),
        )
        conn.execute(
            "UPDATE orders SET payment_status = 'confirmed', updated_at = ? WHERE id = ?",
            (now, order_id),
        )
        conn.execute(
            """INSERT INTO payment_events
               (id, order_id, charge_id, source, provider_status, amount_cents, payload_hash,
                signature_ok, actor, actor_ref, run_id, ts)
               VALUES (?, ?, NULL, 'manual', 'delivered', ?, NULL, 1, 'human', ?, NULL, ?)""",
            (uuid7(now), order_id, amount, actor_ref, now),
        )
    updated = get_order(conn, order_id)
    if updated is None:
        raise DeliveryPaymentError("pedido não encontrado após faturar")
    return updated
