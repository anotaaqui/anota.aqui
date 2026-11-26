"""Cancelamento e estorno manual de pedidos.

O operador confirma na aplicação e a mensagem para o cliente é criada na caixa
de saída. O dinheiro só volta depois da devolução manual no Mercado Pago/caixa.
"""

from __future__ import annotations

import sqlite3
import time
from typing import Any

from ..ids import uuid7
from ..money import cents_to_brl
from ..outbox import repo as outbox
from ..whatsapp import flow
from .repo import get_order, transition_order


class RefundError(RuntimeError):
    pass


def _now() -> int:
    return int(time.time() * 1000)


def _start_retention(conn: sqlite3.Connection, customer_id: str) -> None:
    row = conn.execute(
        """SELECT id FROM whatsapp_threads WHERE customer_id = ?
           ORDER BY updated_at DESC LIMIT 1""",
        (customer_id,),
    ).fetchone()
    if row is not None:
        flow.start_retention(conn, row["id"])


def cancel_order(
    conn: sqlite3.Connection,
    order_id: str,
    *,
    reason: str = "",
    notify: bool = True,
) -> dict[str, Any]:
    order = get_order(conn, order_id)
    if order is None:
        raise RefundError("pedido não encontrado")
    if order["payment_status"] == "confirmed":
        raise RefundError("pedido já pago; use o estorno")
    if order["status"] in ("canceled", "refunded", "delivered", "picked_up"):
        raise RefundError("pedido não pode ser cancelado neste status")

    reason = (reason or "").strip()[:300]
    updated = transition_order(
        conn,
        order_id,
        "canceled",
        actor="human",
        actor_ref=reason or "cancelado pelo operador",
    )
    message_id = None
    if notify:
        body = flow.RETENTION_MESSAGE
        item = outbox.enqueue(
            conn,
            theme="suporte",
            customer_id=updated["customer_id"],
            order_id=updated["id"],
            body=body,
            event_key="canceled",
            priority=20,
            actor="human",
        )
        message_id = item["id"]
    _start_retention(conn, updated["customer_id"])

    return {"status": updated["status"], "message_id": message_id}


def refund_order(
    conn: sqlite3.Connection,
    order_id: str,
    *,
    reason: str = "",
    notify: bool = True,
) -> dict[str, Any]:
    order = get_order(conn, order_id)
    if order is None:
        raise RefundError("pedido não encontrado")
    if order["payment_status"] != "confirmed":
        raise RefundError("pedido não pago; use o cancelamento")
    if order["status"] in ("canceled", "refunded"):
        raise RefundError("pedido já encerrado")

    reason = (reason or "").strip()[:300]
    updated = transition_order(
        conn,
        order_id,
        "refunded",
        actor="human",
        actor_ref=reason or "estorno manual",
    )
    now = _now()
    conn.execute(
        "UPDATE orders SET payment_status = 'refunded', updated_at = ? WHERE id = ?",
        (now, order_id),
    )
    conn.execute(
        "UPDATE payments SET status = 'refunded' WHERE order_id = ? AND status = 'confirmed'",
        (order_id,),
    )
    conn.execute(
        """INSERT INTO payment_events
           (id, order_id, charge_id, source, provider_status, amount_cents, payload_hash,
            signature_ok, actor, actor_ref, run_id, ts)
           VALUES (?, ?, NULL, 'manual', 'refunded', ?, NULL, 1, 'human', ?, NULL, ?)""",
        (uuid7(now), order_id, int(order["total_cents"]), reason or "estorno manual", now),
    )

    message_id = None
    if notify:
        body = (
            f"Pedido #{updated['number']} estornado.\n"
            f"A devolução de {cents_to_brl(int(order['total_cents']))} será feita manualmente. "
            "Assim que concluir, avisamos."
        )
        if reason:
            body += f"\nMotivo: {reason}."
        item = outbox.enqueue(
            conn,
            theme="suporte",
            customer_id=updated["customer_id"],
            order_id=updated["id"],
            body=body,
            event_key="refunded",
            priority=20,
            actor="human",
        )
        message_id = item["id"]
    _start_retention(conn, updated["customer_id"])

    return {"status": "refunded", "message_id": message_id}
