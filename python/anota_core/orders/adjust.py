"""Ajuste de valor do pedido: desconto em % ou valor final.

O atendente pode declarar o desconto por aniversário, cliente fiel, promoção
etc. O total e a cobrança Pix acompanham o novo valor.
"""

from __future__ import annotations

import json
import sqlite3
import time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from ..db import transaction
from ..ids import uuid7
from .repo import get_order

ADJUSTABLE_STATUSES = (
    "draft",
    "quoted",
    "awaiting_payment",
    "paid_confirmed",
    "dispatched",
    "in_production",
    "ready",
    "out_for_delivery",
)


class OrderAdjustError(ValueError):
    pass


def _now() -> int:
    return int(time.time() * 1000)


def _percent_value(percent: Decimal | str) -> Decimal:
    try:
        value = Decimal(str(percent).replace("%", "").replace(",", ".").strip())
    except InvalidOperation as error:
        raise OrderAdjustError("percentual inválido") from error
    if value < 0 or value > 100:
        raise OrderAdjustError("percentual deve ficar entre 0 e 100")
    return value


def apply_discount(
    conn: sqlite3.Connection,
    order_id: str,
    *,
    percent: Decimal | str | None = None,
    discount_cents: int | None = None,
    final_total_cents: int | None = None,
    reason: str | None = None,
    actor_ref: str = "atendente",
) -> dict[str, Any]:
    order = get_order(conn, order_id)
    if order is None:
        raise OrderAdjustError("pedido não encontrado")
    if order["status"] not in ADJUSTABLE_STATUSES:
        raise OrderAdjustError("pedido já finalizado; valor não pode ser alterado")
    if order["payment_status"] != "pending":
        raise OrderAdjustError("pagamento já confirmado; valor não pode ser alterado")

    base = int(order["subtotal_cents"]) + int(order["delivery_fee_cents"])
    if base <= 0:
        raise OrderAdjustError("pedido sem valor para descontar")

    given = [
        value
        for value in (percent, discount_cents, final_total_cents)
        if value is not None
    ]
    if len(given) != 1:
        raise OrderAdjustError("informe percentual, desconto ou valor final")

    percent_value: Decimal | None = None
    if percent is not None:
        percent_value = _percent_value(percent)
        discount = int(
            (Decimal(base) * percent_value / Decimal(100)).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )
    elif final_total_cents is not None:
        if not isinstance(final_total_cents, int) or isinstance(final_total_cents, bool):
            raise OrderAdjustError("valor final inválido")
        if final_total_cents < 0 or final_total_cents > base:
            raise OrderAdjustError("valor final deve ficar entre zero e o total do pedido")
        discount = base - final_total_cents
    else:
        if not isinstance(discount_cents, int) or isinstance(discount_cents, bool):
            raise OrderAdjustError("desconto inválido")
        if discount_cents < 0 or discount_cents > base:
            raise OrderAdjustError("desconto deve ficar entre zero e o total do pedido")
        discount = discount_cents

    total = base - discount
    previous_total = int(order["total_cents"])
    reason_text = (reason or "").strip() or None
    now = _now()
    meta: dict[str, Any] = {
        "adjustment": "discount",
        "previous_total_cents": previous_total,
        "discount_cents": discount,
        "total_cents": total,
        "reason": reason_text,
    }
    if percent_value is not None:
        meta["percent"] = str(percent_value)

    with transaction(conn):
        conn.execute(
            """UPDATE orders SET discount_cents = ?, total_cents = ?, updated_at = ?
               WHERE id = ?""",
            (discount, total, now, order_id),
        )
        conn.execute(
            """INSERT INTO order_events
               (id, order_id, from_status, to_status, actor, actor_ref, run_id, ts, meta_json)
               VALUES (?, ?, ?, ?, 'human', ?, NULL, ?, ?)""",
            (
                uuid7(now),
                order_id,
                order["status"],
                order["status"],
                actor_ref,
                now,
                json.dumps(meta, ensure_ascii=False),
            ),
        )

    updated = get_order(conn, order_id)
    if updated is None:
        raise OrderAdjustError("pedido não encontrado após ajuste")
    return updated
