"""Pedidos: criação, transições e confirmação de pagamento."""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import time
from typing import Any

from ..db import transaction
from ..fsm import (
    OrderContext,
    OrderStatus,
    PaymentEvidence,
    PaymentSource,
    assert_transition,
)
from ..ids import uuid7
from ..money import assert_cents


def _now() -> int:
    return int(time.time() * 1000)


def get_order(conn: sqlite3.Connection, order_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    return dict(row) if row is not None else None


def create_order(
    conn: sqlite3.Connection,
    *,
    customer_id: str,
    channel: str,
    items: list[dict[str, Any]],
    delivery_fee_cents: int = 0,
    discount_cents: int = 0,
    zone_id: str | None = None,
    address_id: str | None = None,
    notes: str | None = None,
    created_by: str | None = None,
    eta_minutes: int | None = 40,
    run_id: str | None = None,
) -> dict[str, Any]:
    if not items:
        raise ValueError("pedido sem itens")
    if channel not in ("whatsapp", "panel", "qr", "phone"):
        raise ValueError(f"canal inválido: {channel}")

    subtotal = 0
    for item in items:
        qty = int(item.get("qty", 1))
        if qty <= 0:
            raise ValueError(f"quantidade inválida: {qty}")
        subtotal += assert_cents(int(item["unit_price_cents"]), "preço unitário") * qty

    fee = assert_cents(delivery_fee_cents, "taxa de entrega")
    discount = assert_cents(discount_cents, "desconto")
    total = subtotal + fee - discount
    if total < 0:
        raise ValueError("total negativo")

    now = _now()
    order_id = uuid7(now)

    with transaction(conn):
        row = conn.execute("SELECT COALESCE(MAX(number), 0) + 1 AS next FROM orders").fetchone()
        number = int(row["next"])
        conn.execute(
            """
            INSERT INTO orders
              (id, number, customer_id, channel, status, subtotal_cents, delivery_fee_cents,
               discount_cents, total_cents, payment_status, address_id, zone_id, notes,
               created_by, tracking_token, eta_minutes, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'draft', ?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id, number, customer_id, channel, subtotal, fee, discount, total,
                address_id, zone_id, notes, created_by, secrets.token_hex(16), eta_minutes, now, now,
            ),
        )
        for item in items:
            conn.execute(
                """
                INSERT INTO order_items
                  (id, order_id, item_id, name_snapshot, unit_price_cents, qty, notes, station_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uuid7(now), order_id, item.get("item_id"), item["name"],
                    int(item["unit_price_cents"]), int(item.get("qty", 1)),
                    item.get("notes"), item.get("station_id"), now,
                ),
            )
        conn.execute(
            """INSERT INTO order_events (id, order_id, from_status, to_status, actor, actor_ref, run_id, ts)
               VALUES (?, ?, NULL, 'draft', 'human', ?, ?, ?)""",
            (uuid7(now), order_id, created_by, run_id, now),
        )

    order = get_order(conn, order_id)
    if order is None:
        raise RuntimeError("pedido não encontrado após criação")
    return order


def transition_order(
    conn: sqlite3.Connection,
    order_id: str,
    target: OrderStatus,
    *,
    actor: str = "human",
    actor_ref: str | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    with transaction(conn):
        order = get_order(conn, order_id)
        if order is None:
            raise ValueError(f"pedido não encontrado: {order_id}")
        context = OrderContext(
            status=order["status"],
            payment_status=order["payment_status"],
            actor=actor,  # type: ignore[arg-type]
            expected_total_cents=order["total_cents"],
        )
        assert_transition(context, target)
        now = _now()
        cursor = conn.execute(
            "UPDATE orders SET status = ?, updated_at = ? WHERE id = ? AND status = ?",
            (target, now, order_id, order["status"]),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("conflito de concorrência na transição")
        conn.execute(
            """INSERT INTO order_events (id, order_id, from_status, to_status, actor, actor_ref, run_id, ts)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (uuid7(now), order_id, order["status"], target, actor, actor_ref, run_id, now),
        )
    updated = get_order(conn, order_id)
    if updated is None:
        raise RuntimeError("pedido não encontrado após transição")
    return updated


def confirm_payment(
    conn: sqlite3.Connection,
    order_id: str,
    *,
    amount_cents: int,
    method: str,
    actor: str,
    actor_ref: str | None,
    source: PaymentSource,
    charge_id: str | None = None,
    run_id: str | None = None,
    provider_status: str | None = None,
    payload_hash: str | None = None,
) -> dict[str, Any]:
    """Confirma pagamento. Provider exige evidência verificada e valor exato."""
    assert_cents(amount_cents, "valor do pagamento")

    order = get_order(conn, order_id)
    if order is None:
        raise ValueError(f"pedido não encontrado: {order_id}")

    in_place = order["status"] in (
        "paid_confirmed",
        "dispatched",
        "in_production",
        "ready",
        "out_for_delivery",
        "delivered",
        "picked_up",
    )
    if in_place and order["payment_status"] == "confirmed":
        return order

    if in_place:
        # Pedido já aceito/em produção: confirma o pagamento sem mudar a etapa.
        if amount_cents != order["total_cents"]:
            raise ValueError(
                f"pagamento não confere com o total ({amount_cents} != {order['total_cents']})"
            )
    else:
        evidence = (
            PaymentEvidence(source, True, amount_cents) if actor == "provider" else None
        )
        # Pedido em rascunho/orçado também pode ser pago: o Pix pode ser
        # confirmado antes de o atendente iniciar o preparo. A máquina de
        # estados é percorrida até "aguardando pagamento".
        projected_status = (
            "awaiting_payment" if order["status"] in ("draft", "quoted") else order["status"]
        )
        context = OrderContext(
            status=projected_status,  # type: ignore[arg-type]
            payment_status=order["payment_status"],
            actor=actor,  # type: ignore[arg-type]
            evidence=evidence,
            expected_total_cents=order["total_cents"],
        )
        assert_transition(context, "paid_confirmed")

        if actor != "provider" and amount_cents > order["total_cents"]:
            raise ValueError(
                f"pagamento maior que o total ({amount_cents} > {order['total_cents']})"
            )

        if order["status"] in ("draft", "quoted"):
            if order["status"] == "draft":
                transition_order(
                    conn,
                    order_id,
                    "quoted",
                    actor="system",
                    actor_ref="pagamento confirmado",
                )
            transition_order(
                conn,
                order_id,
                "awaiting_payment",
                actor="system",
                actor_ref="pagamento confirmado",
            )
            refreshed = get_order(conn, order_id)
            if refreshed is None:
                raise RuntimeError("pedido não encontrado após preparar pagamento")
            order = refreshed

    now = _now()
    target_status = order["status"] if in_place else "paid_confirmed"
    with transaction(conn):
        conn.execute(
            """
            INSERT INTO payments
              (id, order_id, method, amount_cents, status, confirmed_by, evidence_ref, created_at, confirmed_at)
            VALUES (?, ?, ?, ?, 'confirmed', ?, ?, ?, ?)
            """,
            (
                uuid7(now), order_id, method, amount_cents, actor_ref,
                charge_id or payload_hash, now, now,
            ),
        )
        conn.execute(
            "UPDATE orders SET status = ?, payment_status = 'confirmed', payment_method = ?, updated_at = ? WHERE id = ?",
            (target_status, method, now, order_id),
        )
        conn.execute(
            """INSERT INTO order_events (id, order_id, from_status, to_status, actor, actor_ref, run_id, ts)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (uuid7(now), order_id, order["status"], target_status, actor, actor_ref, run_id, now),
        )
        conn.execute(
            """INSERT INTO payment_events
               (id, order_id, charge_id, source, provider_status, amount_cents, payload_hash,
                signature_ok, actor, actor_ref, run_id, ts)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                uuid7(now), order_id, charge_id, source, provider_status, amount_cents,
                payload_hash, 1 if actor == "provider" else 0, actor, actor_ref, run_id, now,
            ),
        )

    updated = get_order(conn, order_id)
    if updated is None:
        raise RuntimeError("pedido não encontrado após pagamento")
    if updated.get("fulfillment") == "delivery" and not updated.get("address_id"):
        conn.execute(
            "UPDATE orders SET address_pending = 1 WHERE id = ?", (order_id,)
        )
        try:
            from . import address as order_address

            order_address.request_address(conn, order_id)
        except Exception:  # noqa: BLE001
            pass
    # Comanda automática da cozinha ao entrar em "Novos".
    try:
        from ..printing import service as printing

        printing.on_order_new(conn, order_id)
    except Exception:  # noqa: BLE001
        pass
    # O pedido fica em "Novos". A cozinha ou o atendente inicia o preparo.
    return updated


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
