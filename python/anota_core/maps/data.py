"""Pontos do mapa: clientes e pedidos com endereço geocodificado."""

from __future__ import annotations

import sqlite3
import time
from typing import Any

FILTERS = ("customers", "todo", "progress", "delivered", "receivable", "all")
TODO_STATUSES = ("paid_confirmed", "dispatched", "in_production", "ready")
ACTIVE_STATUSES = TODO_STATUSES + ("out_for_delivery",)
DONE_STATUSES = ("delivered", "picked_up")
ADDRESS_FIELDS = (
    "id",
    "label",
    "street",
    "number",
    "complement",
    "district",
    "city",
    "state",
    "postal_code",
    "lat",
    "lng",
)


def _now() -> int:
    return int(time.time() * 1000)


def _address(row: sqlite3.Row) -> dict[str, Any]:
    return {field: row[field] for field in ADDRESS_FIELDS if field in row.keys()}


def _customers(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT c.id, c.name, c.phone_e164 AS phone,
                  a.id AS a_id, a.label AS a_label, a.street AS a_street,
                  a.number AS a_number, a.complement AS a_complement,
                  a.district AS a_district, a.city AS a_city, a.state AS a_state,
                  a.postal_code AS a_postal_code, a.lat AS a_lat, a.lng AS a_lng
           FROM customers c
           JOIN addresses a ON a.id = (
               SELECT id FROM addresses
               WHERE customer_id = c.id AND lat IS NOT NULL AND lng IS NOT NULL
               ORDER BY updated_at DESC LIMIT 1
           )
           ORDER BY c.name"""
    ).fetchall()
    result = []
    for row in rows:
        result.append(
            {
                "id": row["id"],
                "name": row["name"],
                "phone": row["phone"],
                "lat": row["a_lat"],
                "lng": row["a_lng"],
                "address": {
                    "id": row["a_id"],
                    "label": row["a_label"],
                    "street": row["a_street"],
                    "number": row["a_number"],
                    "complement": row["a_complement"],
                    "district": row["a_district"],
                    "city": row["a_city"],
                    "state": row["a_state"],
                    "postal_code": row["a_postal_code"],
                    "lat": row["a_lat"],
                    "lng": row["a_lng"],
                },
            }
        )
    return result


def _orders(
    conn: sqlite3.Connection, statuses: tuple[str, ...] | None = None
) -> list[dict[str, Any]]:
    begin = _now() - 90 * 86_400_000
    params: list[Any] = [begin]
    clause = ""
    if statuses:
        clause = f" AND o.status IN ({','.join('?' for _ in statuses)})"
        params.extend(statuses)
    rows = conn.execute(
        f"""SELECT o.id, o.number, o.status, o.total_cents, o.payment_status,
                   o.payment_method, o.created_at, c.name AS customer,
                   a.id AS a_id, a.label AS a_label, a.street AS a_street,
                   a.number AS a_number, a.complement AS a_complement,
                   a.district AS a_district, a.city AS a_city, a.state AS a_state,
                   a.postal_code AS a_postal_code, a.lat AS a_lat, a.lng AS a_lng
            FROM orders o
            JOIN customers c ON c.id = o.customer_id
            JOIN addresses a ON a.id = o.address_id
            WHERE o.created_at >= ?
              AND a.lat IS NOT NULL AND a.lng IS NOT NULL
              {clause}
            ORDER BY o.created_at DESC""",
        params,
    ).fetchall()
    result = []
    for row in rows:
        result.append(
            {
                "id": row["id"],
                "number": row["number"],
                "status": row["status"],
                "total_cents": row["total_cents"],
                "payment_status": row["payment_status"],
                "payment_method": row["payment_method"],
                "created_at": row["created_at"],
                "customer": row["customer"],
                "lat": row["a_lat"],
                "lng": row["a_lng"],
                "address": {
                    "id": row["a_id"],
                    "label": row["a_label"],
                    "street": row["a_street"],
                    "number": row["a_number"],
                    "complement": row["a_complement"],
                    "district": row["a_district"],
                    "city": row["a_city"],
                    "state": row["a_state"],
                    "postal_code": row["a_postal_code"],
                    "lat": row["a_lat"],
                    "lng": row["a_lng"],
                },
            }
        )
    return result


def _counts(conn: sqlite3.Connection) -> dict[str, int]:
    def count(sql: str, params: tuple[Any, ...] = ()) -> int:
        row = conn.execute(sql, params).fetchone()
        return int(row["n"]) if row is not None else 0

    placeholders = ",".join("?" for _ in TODO_STATUSES)
    active = ",".join("?" for _ in ACTIVE_STATUSES)
    done = ",".join("?" for _ in DONE_STATUSES)
    return {
        "customers": count(
            """SELECT COUNT(*) AS n FROM customers c
               WHERE EXISTS (
                   SELECT 1 FROM addresses a
                   WHERE a.customer_id = c.id
                     AND a.lat IS NOT NULL AND a.lng IS NOT NULL
               )"""
        ),
        "todo": count(
            f"""SELECT COUNT(*) AS n FROM orders o
                JOIN addresses a ON a.id = o.address_id
                WHERE o.status IN ({placeholders})
                  AND a.lat IS NOT NULL AND a.lng IS NOT NULL""",
            TODO_STATUSES,
        ),
        "progress": count(
            """SELECT COUNT(*) AS n FROM orders o
               JOIN addresses a ON a.id = o.address_id
               WHERE o.status = 'out_for_delivery'
                 AND a.lat IS NOT NULL AND a.lng IS NOT NULL"""
        ),
        "delivered": count(
            f"""SELECT COUNT(*) AS n FROM orders o
                JOIN addresses a ON a.id = o.address_id
                WHERE o.status IN ({done})
                  AND a.lat IS NOT NULL AND a.lng IS NOT NULL""",
            DONE_STATUSES,
        ),
        "receivable": count(
            f"""SELECT COUNT(*) AS n FROM orders o
                JOIN addresses a ON a.id = o.address_id
                WHERE o.payment_status = 'pending'
                  AND o.status IN ({active})
                  AND a.lat IS NOT NULL AND a.lng IS NOT NULL""",
            ACTIVE_STATUSES,
        ),
        "all": count(
            """SELECT COUNT(*) AS n FROM orders o
               JOIN addresses a ON a.id = o.address_id
               WHERE a.lat IS NOT NULL AND a.lng IS NOT NULL"""
        ),
    }


def map_points(conn: sqlite3.Connection, filter_name: str = "todo") -> dict[str, Any]:
    selected = filter_name if filter_name in FILTERS else "todo"
    customers: list[dict[str, Any]] = []
    orders: list[dict[str, Any]] = []
    if selected == "customers":
        customers = _customers(conn)
    elif selected == "todo":
        orders = _orders(conn, TODO_STATUSES)
    elif selected == "progress":
        orders = _orders(conn, ("out_for_delivery",))
    elif selected == "delivered":
        orders = _orders(conn, DONE_STATUSES)
    elif selected == "receivable":
        orders = [
            order
            for order in _orders(conn, ACTIVE_STATUSES)
            if order["payment_status"] == "pending"
        ]
    else:
        customers = _customers(conn)
        orders = _orders(conn)
    missing = conn.execute(
        """SELECT COUNT(*) AS n FROM orders
           WHERE status IN ('paid_confirmed','dispatched','in_production','ready','out_for_delivery')
             AND address_id IS NULL"""
    ).fetchone()["n"]
    placeholders = ",".join("?" for _ in ACTIVE_STATUSES)
    pending_geocode = conn.execute(
        f"""SELECT COUNT(*) AS n FROM orders o
            JOIN addresses a ON a.id = o.address_id
            WHERE o.status IN ({placeholders})
              AND (a.lat IS NULL OR a.lng IS NULL)""",
        ACTIVE_STATUSES,
    ).fetchone()["n"]
    return {
        "filter": selected,
        "customers": customers,
        "orders": orders,
        "counts": _counts(conn),
        "missing_addresses": int(missing),
        "pending_geocode": int(pending_geocode),
    }
