"""Serviço de pagamentos: Mercado Pago e declaração do administrador."""

from __future__ import annotations

import sqlite3
import time
from typing import Any

from ..customers import payment_methods
from ..fsm import OrderTransitionError
from ..ids import uuid7
from ..notifications import notify_transition
from ..orders import adjust as order_adjust
from ..orders.repo import confirm_payment, get_order, sha256_text, transition_order
from .mercadopago import MercadoPagoClient
from .settings import (
    PaymentPolicyError,
    get_manual_confirmation,
    get_mercadopago_token,
    get_policy,
    is_admin,
    manual_confirmation_available,
)


def _now() -> int:
    return int(time.time() * 1000)


def _charge_public(charge: dict[str, Any]) -> dict[str, Any]:
    return {
        "charge_id": charge["id"],
        "provider": charge["provider"],
        "status": charge["status"],
        "amount_cents": charge["amount_cents"],
        "copy_paste": charge["copy_paste"],
        "qr_image": charge["qr_image"],
        "expires_at": charge["expires_at"],
        "provider_payment_id": charge["provider_payment_id"],
    }


def get_charge(conn: sqlite3.Connection, charge_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM payment_charges WHERE id = ?", (charge_id,)).fetchone()
    return dict(row) if row is not None else None


def pending_charge(conn: sqlite3.Connection, order_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM payment_charges WHERE order_id = ? AND status = 'pending' ORDER BY created_at DESC LIMIT 1",
        (order_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def supersede_pending(conn: sqlite3.Connection, order_id: str) -> int:
    """Cancela a cobrança pendente para permitir gerar outra com novo valor."""
    now = _now()
    cursor = conn.execute(
        "UPDATE payment_charges SET status = 'canceled', updated_at = ? WHERE order_id = ? AND status = 'pending'",
        (now, order_id),
    )
    return cursor.rowcount


def get_status(conn: sqlite3.Connection, order_id: str) -> dict[str, Any]:
    order = get_order(conn, order_id)
    if order is None:
        raise ValueError(f"pedido não encontrado: {order_id}")
    policy = get_policy(conn)
    charge = pending_charge(conn, order_id)
    return {
        "order_id": order_id,
        "order_status": order["status"],
        "payment_status": order["payment_status"],
        "mode": policy.mode,
        "declaration_allowed": manual_confirmation_available(conn),
        "charge": _charge_public(charge) if charge else None,
    }


def create_charge(
    conn: sqlite3.Connection,
    order_id: str,
    *,
    client: MercadoPagoClient | None = None,
) -> dict[str, Any]:
    policy = get_policy(conn)
    if policy.mode != "mercadopago":
        raise PaymentPolicyError("modo manual ativo: gere a cobrança pelo Pix do administrador")

    order = get_order(conn, order_id)
    if order is None:
        raise ValueError(f"pedido não encontrado: {order_id}")
    if order["status"] not in ("draft", "quoted", "awaiting_payment"):
        raise ValueError(f"pedido em {order['status']} não aceita cobrança")

    existing = pending_charge(conn, order_id)
    if existing is not None:
        return _charge_public(existing)

    token = get_mercadopago_token(conn)
    sdk = client or MercadoPagoClient(token)
    now = _now()
    charge_id = uuid7(now)
    external_reference = f"{order_id}:{charge_id}"
    result = sdk.create_pix(
        amount_cents=order["total_cents"],
        description=f"Pedido #{order['number']}",
        external_reference=external_reference,
        idempotency_key=(
            f"order-{order['id']}-{order['total_cents']}-{order['updated_at']}"
        ),
    )

    conn.execute(
        """
        INSERT INTO payment_charges
          (id, order_id, provider, provider_payment_id, external_reference, amount_cents,
           status, copy_paste, qr_image, expires_at, last_checked_at, attempts,
           fee_cents, net_amount_cents, environment, created_at, updated_at)
        VALUES (?, ?, 'mercadopago', ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
        """,
        (
            charge_id,
            order_id,
            result.provider_payment_id,
            external_reference,
            order["total_cents"],
            "pending",
            result.copy_paste,
            result.qr_image,
            result.expires_at_ms,
            now,
            result.fee_cents,
            result.net_cents,
            "test" if policy.mp_sandbox else "production",
            now,
            now,
        ),
    )
    conn.execute(
        "UPDATE orders SET payment_method = 'pix_static', updated_at = ? WHERE id = ?",
        (now, order_id),
    )
    payment_methods.remember_order(
        conn, order_id, "pix_static", provider="mercadopago"
    )
    stored = get_charge(conn, charge_id)
    if stored is None:
        raise RuntimeError("cobrança não encontrada após criação")
    return _charge_public(stored)


def adjust_order(
    conn: sqlite3.Connection,
    order_id: str,
    *,
    percent: str | None = None,
    discount_cents: int | None = None,
    final_total_cents: int | None = None,
    reason: str | None = None,
    actor_ref: str = "atendente",
    client: MercadoPagoClient | None = None,
) -> dict[str, Any]:
    """Ajusta o valor e regenera a cobrança Pix pendente, se houver."""
    before = pending_charge(conn, order_id)
    updated = order_adjust.apply_discount(
        conn,
        order_id,
        percent=percent,
        discount_cents=discount_cents,
        final_total_cents=final_total_cents,
        reason=reason,
        actor_ref=actor_ref,
    )
    charge = None
    charge_error = None
    charge_changed = False
    if before is not None and before["amount_cents"] != updated["total_cents"]:
        supersede_pending(conn, order_id)
        charge_changed = True
        if (
            updated["total_cents"] > 0
            and get_policy(conn).mode == "mercadopago"
            and updated["payment_method"] == "pix_static"
        ):
            try:
                charge = create_charge(conn, order_id, client=client)
            except Exception as error:  # noqa: BLE001
                charge_error = str(error)[:200]
    return {
        "order": updated,
        "charge": charge,
        "charge_changed": charge_changed,
        "charge_error": charge_error,
    }


def refresh_charge(
    conn: sqlite3.Connection,
    charge_id: str,
    *,
    client: MercadoPagoClient | None = None,
) -> dict[str, Any]:
    charge = get_charge(conn, charge_id)
    if charge is None:
        raise ValueError(f"cobrança não encontrada: {charge_id}")
    if charge["status"] != "pending":
        return _charge_public(charge)

    token = get_mercadopago_token(conn)
    sdk = client or MercadoPagoClient(token)
    result = sdk.get_payment(charge["provider_payment_id"])

    now = _now()
    conn.execute(
        "UPDATE payment_charges SET last_checked_at = ?, attempts = attempts + 1, updated_at = ? WHERE id = ?",
        (now, now, charge_id),
    )

    payload_hash = sha256_text(
        f"{charge['provider_payment_id']}:{result.status}:{result.amount_cents}"
    )

    if result.status == "approved":
        if result.amount_cents != charge["amount_cents"]:
            _record_event(
                conn, charge, "mercadopago_poll", "approved", result.amount_cents, payload_hash
            )
            return {**_charge_public(charge), "mismatch": True, "provider_amount_cents": result.amount_cents}

        try:
            confirm_payment(
                conn,
                charge["order_id"],
                amount_cents=result.amount_cents,
                method="pix_static",
                actor="provider",
                actor_ref="mercadopago",
                source="mercadopago_poll",
                charge_id=charge_id,
                provider_status="approved",
                payload_hash=payload_hash,
            )
        except OrderTransitionError as error:
            # pagamento já aplicado por outra consulta: idempotente
            if error.code not in ("same_status", "terminal_state"):
                raise

        conn.execute(
            "UPDATE payment_charges SET status = 'approved', fee_cents = COALESCE(?, fee_cents), net_amount_cents = COALESCE(?, net_amount_cents), updated_at = ? WHERE id = ?",
            (result.fee_cents, result.net_cents, now, charge_id),
        )
        payment_methods.remember_order(
            conn, charge["order_id"], "pix_static", provider="mercadopago"
        )
        notify_transition(conn, charge["order_id"], "paid_confirmed")
        updated = get_charge(conn, charge_id)
        order = get_order(conn, charge["order_id"])
        return {
            **_charge_public(updated or charge),
            "order_status": order["status"] if order else "paid_confirmed",
        }

    if result.status in ("rejected", "canceled", "expired", "refunded"):
        conn.execute(
            "UPDATE payment_charges SET status = ?, updated_at = ? WHERE id = ?",
            (result.status, now, charge_id),
        )
        _record_event(
            conn, charge, "mercadopago_poll", result.status, result.amount_cents, payload_hash
        )
        updated = get_charge(conn, charge_id)
        return _charge_public(updated or charge)

    return _charge_public(charge)


def _record_event(
    conn: sqlite3.Connection,
    charge: dict[str, Any],
    source: str,
    provider_status: str,
    amount_cents: int,
    payload_hash: str,
) -> None:
    now = _now()
    conn.execute(
        """INSERT INTO payment_events
           (id, order_id, charge_id, source, provider_status, amount_cents, payload_hash,
            signature_ok, actor, actor_ref, run_id, ts)
           VALUES (?, ?, ?, ?, ?, ?, ?, 1, 'provider', 'mercadopago', NULL, ?)""",
        (
            uuid7(now),
            charge["order_id"],
            charge["id"],
            source,
            provider_status,
            amount_cents,
            payload_hash,
            now,
        ),
    )


def declare_paid(
    conn: sqlite3.Connection,
    order_id: str,
    *,
    declared_by: str,
    declaration: str,
    method: str = "pix_static",
    run_id: str | None = None,
) -> dict[str, Any]:
    policy = get_policy(conn)
    if policy.mode == "manual":
        if not policy.allow_admin_declaration:
            raise PaymentPolicyError("declaração desabilitada pelo administrador")
        if not is_admin(conn, declared_by):
            raise PaymentPolicyError(f"{declared_by!r} não está na lista de administradores")
    elif not get_manual_confirmation(conn):
        raise PaymentPolicyError("confirmação manual desabilitada no Mercado Pago")

    if method not in ("pix_static", "cash", "card"):
        raise PaymentPolicyError(f"forma de pagamento inválida: {method}")

    text = (declaration or "").strip()
    if not text:
        raise PaymentPolicyError("declaração vazia")

    order = get_order(conn, order_id)
    if order is None:
        raise ValueError(f"pedido não encontrado: {order_id}")

    order = confirm_payment(
        conn,
        order_id,
        amount_cents=order["total_cents"],
        method=method,
        actor="human",
        actor_ref=declared_by,
        source="admin_declaration",
        payload_hash=sha256_text(text),
        run_id=run_id,
    )
    payment_methods.remember_order(conn, order_id, method)
    notify_transition(conn, order_id, "paid_confirmed")
    return order
