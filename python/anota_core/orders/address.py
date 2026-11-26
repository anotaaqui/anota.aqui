"""Endereço de entrega do pedido."""

from __future__ import annotations

import sqlite3
import time
from typing import Any

from ..db import transaction
from ..ids import uuid7
from ..kitchen import settings as kitchen_settings
from ..outbox import repo as outbox
from .repo import get_order

FIELDS = (
    "label",
    "street",
    "number",
    "complement",
    "reference",
    "access_notes",
    "district",
    "city",
    "state",
    "postal_code",
)
EDITABLE_STATUSES = (
    "draft",
    "quoted",
    "awaiting_payment",
    "paid_confirmed",
    "dispatched",
    "in_production",
    "ready",
    "out_for_delivery",
    "delivered",
    "picked_up",
)


class AddressError(ValueError):
    pass


def _now() -> int:
    return int(time.time() * 1000)


def _clean(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def normalize(data: dict[str, Any]) -> dict[str, Any]:
    address: dict[str, Any] = {field: _clean(data.get(field)) for field in FIELDS}
    address["label"] = address["label"] or "Entrega"
    for key in ("lat", "lng"):
        value = data.get(key)
        try:
            address[key] = float(value) if value not in (None, "") else None
        except (TypeError, ValueError):
            address[key] = None
    if not address["street"]:
        raise AddressError("informe a rua do endereço")
    return address


def address_for_order(
    conn: sqlite3.Connection, order_id: str
) -> dict[str, Any] | None:
    row = conn.execute(
        """SELECT a.* FROM orders o JOIN addresses a ON a.id = o.address_id
           WHERE o.id = ?""",
        (order_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def _find_similar(
    conn: sqlite3.Connection, customer_id: str, address: dict[str, Any]
) -> sqlite3.Row | None:
    return conn.execute(
        """SELECT * FROM addresses
           WHERE customer_id = ?
             AND lower(street) = lower(?)
             AND COALESCE(number, '') = COALESCE(?, '')
             AND COALESCE(complement, '') = COALESCE(?, '')
           ORDER BY updated_at DESC LIMIT 1""",
        (
            customer_id,
            address["street"],
            address["number"],
            address["complement"],
        ),
    ).fetchone()


def set_address(
    conn: sqlite3.Connection,
    order_id: str,
    data: dict[str, Any],
    *,
    actor_ref: str = "atendente",
) -> dict[str, Any]:
    order = get_order(conn, order_id)
    if order is None:
        raise AddressError("pedido não encontrado")
    if order["status"] not in EDITABLE_STATUSES:
        raise AddressError("pedido não aceita mais alteração de endereço")
    address = normalize(data)
    now = _now()
    with transaction(conn):
        current = None
        if order.get("address_id"):
            current = conn.execute(
                "SELECT * FROM addresses WHERE id = ?", (order["address_id"],)
            ).fetchone()
        if current is not None:
            conn.execute(
                """UPDATE addresses SET label = ?, street = ?, number = ?,
                          complement = ?, reference = ?, access_notes = ?,
                          district = ?, city = ?, state = ?,
                          postal_code = ?, lat = COALESCE(?, lat),
                          lng = COALESCE(?, lng), updated_at = ?
                   WHERE id = ?""",
                (
                    address["label"],
                    address["street"],
                    address["number"],
                    address["complement"],
                    address["reference"],
                    address["access_notes"],
                    address["district"],
                    address["city"],
                    address["state"],
                    address["postal_code"],
                    address["lat"],
                    address["lng"],
                    now,
                    current["id"],
                ),
            )
            address_id = current["id"]
        else:
            similar = _find_similar(conn, order["customer_id"], address)
            if similar is not None:
                address_id = similar["id"]
                conn.execute(
                    """UPDATE addresses SET label = ?, reference = ?, access_notes = ?,
                              district = ?, city = ?, state = ?, postal_code = ?,
                              lat = COALESCE(?, lat), lng = COALESCE(?, lng),
                              updated_at = ?
                       WHERE id = ?""",
                    (
                        address["label"],
                        address["reference"],
                        address["access_notes"],
                        address["district"],
                        address["city"],
                        address["state"],
                        address["postal_code"],
                        address["lat"],
                        address["lng"],
                        now,
                        address_id,
                    ),
                )
            else:
                address_id = uuid7(now)
                conn.execute(
                    """INSERT INTO addresses
                         (id, customer_id, label, street, number, complement,
                          reference, access_notes, district, city, state,
                          postal_code, lat, lng, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        address_id,
                        order["customer_id"],
                        address["label"],
                        address["street"],
                        address["number"],
                        address["complement"],
                        address["reference"],
                        address["access_notes"],
                        address["district"],
                        address["city"],
                        address["state"],
                        address["postal_code"],
                        address["lat"],
                        address["lng"],
                        now,
                        now,
                    ),
                )
        conn.execute(
            "UPDATE orders SET address_id = ?, address_pending = 0, updated_at = ? WHERE id = ?",
            (address_id, now, order_id),
        )
    stored = address_for_order(conn, order_id)
    if stored is None:
        raise AddressError("endereço não encontrado após salvar")
    if order.get("fulfillment") == "delivery":
        if (
            order["status"] == "awaiting_payment"
            and order.get("payment_method") in ("cash", "card")
        ):
            try:
                from . import delivery

                delivery.start_production(
                    conn, order_id, actor_ref="endereço confirmado"
                )
            except Exception:  # noqa: BLE001
                pass
            notify_address_confirmed(conn, order_id)
        elif order["status"] == "paid_confirmed" and order.get("address_pending"):
            notify_address_confirmed(conn, order_id)
    return stored


def request_message(conn: sqlite3.Connection) -> str:
    parts = [
        "Para a entrega, me confirme o endereço completo: rua, número, bairro e cidade."
    ]
    if kitchen_settings.get_request_reference(conn):
        parts.append("Inclua um ponto de referência.")
    if kitchen_settings.get_request_access(conn):
        parts.append(
            "É para subir? Se sim, informe o andar/apto e se tem elevador."
        )
    return " ".join(parts)


def request_address(
    conn: sqlite3.Connection, order_id: str, *, actor_ref: str = "system"
) -> dict[str, Any] | None:
    order = get_order(conn, order_id)
    if order is None or order["status"] in ("delivered", "picked_up", "canceled", "refunded"):
        return None
    exists = conn.execute(
        "SELECT 1 FROM outbox_items WHERE order_id = ? AND event_key = 'address_request'",
        (order_id,),
    ).fetchone()
    if exists is not None:
        return None
    return outbox.enqueue(
        conn,
        theme="pedido",
        customer_id=order["customer_id"],
        order_id=order_id,
        body=request_message(conn),
        event_key="address_request",
        actor=actor_ref,
    )


def notify_address_confirmed(
    conn: sqlite3.Connection, order_id: str
) -> dict[str, Any] | None:
    order = get_order(conn, order_id)
    if order is None:
        return None
    exists = conn.execute(
        "SELECT 1 FROM outbox_items WHERE order_id = ? AND event_key = 'address_confirmed'",
        (order_id,),
    ).fetchone()
    if exists is not None:
        return None
    return outbox.enqueue(
        conn,
        theme="producao",
        customer_id=order["customer_id"],
        order_id=order_id,
        body="Endereço anotado. Seu pedido entrou na fila da cozinha. Chega rapidinho.",
        event_key="address_confirmed",
        actor="system",
    )


def format_address(
    address: dict[str, Any] | None, *, separator: str = "\n"
) -> str:
    if not address:
        return ""
    line1 = " ".join(
        part
        for part in (
            str(address.get("street") or "").strip(),
            str(address.get("number") or "").strip(),
        )
        if part
    )
    if address.get("complement"):
        line1 += f" - {str(address['complement']).strip()}"
    parts = [line1] if line1 else []
    district = str(address.get("district") or "").strip()
    city = str(address.get("city") or "").strip()
    state = str(address.get("state") or "").strip()
    line2 = " - ".join(part for part in (district, city) if part)
    if state:
        line2 = f"{line2}/{state}" if line2 else state
    if address.get("postal_code"):
        cep = str(address["postal_code"]).strip()
        line2 = f"{line2} · CEP {cep}" if line2 else f"CEP {cep}"
    if line2:
        parts.append(line2)
    if address.get("reference"):
        parts.append(f"Referência: {str(address['reference']).strip()}")
    if address.get("access_notes"):
        parts.append(f"Acesso: {str(address['access_notes']).strip()}")
    return separator.join(parts)
