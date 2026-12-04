"""Console local do anota.aqui (produto, não painel de progresso)."""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from ..alerts import add as add_alert
from ..alerts import clear as clear_alerts
from ..alerts import list_recent as list_alerts
from ..alerts import mark_all_read, mark_read, remove as remove_alert, unread_count
from ..ai import deepseek as ai_deepseek
from ..ai import menu as ai_menu
from ..ai import settings as ai_settings
from ..ai import worker as ai_worker
from ..ai.settings import AIError
from ..analytics import kpis as analytics_kpis
from ..catalog import assistant as menu_assistant
from ..catalog import kicardapio
from ..catalog import manage as catalog_manage
from ..catalog.assistant import MenuAssistantError
from ..catalog.kicardapio import CatalogImportError
from ..customers import payment_methods
from ..db import migrate, open_db, transaction
from ..whatsapp import auto_reply as whatsapp_auto_reply
from ..whatsapp import bidi as whatsapp_bidi
from ..whatsapp import composer as whatsapp_composer
from ..whatsapp import contacts as whatsapp_contacts
from ..whatsapp import inbound as whatsapp_inbound
from ..whatsapp import supervisor as whatsapp_supervisor
from ..whatsapp import settings as whatsapp_settings
from ..whatsapp import menu_card as whatsapp_menu_card
from ..whatsapp.composer import ComposerError
from ..whatsapp.menu_card import MenuCardError
from ..expenses import csv_import as expense_import
from ..expenses import repo as expenses
from ..expenses.classify import ExpenseError
from ..fsm import ORDER_STATUSES, OrderTransitionError, next_statuses
from ..ids import uuid7
from ..kitchen import settings as kitchen_settings
from ..maps import data as map_data
from ..maps import geocode as map_geocode
from ..money import brl_to_cents, cents_to_brl
from ..notifications import notify_transition, public_base
from .. import informativos
from .. import telemetria
from ..orders import address as order_address
from ..orders import ai as orders_ai
from ..orders import correction as order_correction
from ..orders import delivery as order_delivery
from ..orders import payment_intent as order_payment_intent
from ..orders import refunds as order_refunds
from ..orders import timing as order_timing
from ..orders.adjust import OrderAdjustError
from ..orders.ai import OrderAIError
from ..orders.delivery import DeliveryPaymentError
from ..orders.refunds import RefundError
from ..orders.repo import confirm_payment, create_order, get_order, transition_order
from ..outbox import repo as outbox
from ..paths import ensure_parent, resolve_db_path
from ..payments import mp as mp_panel
from ..payments import service as payments
from ..payments.mercadopago import MercadoPagoError
from ..printing import service as printing
from ..payments.settings import (
    PaymentPolicyError,
    configure_mercadopago,
    get_policy,
    get_mercadopago_token,
    manual_confirmation_available,
    set_manual_confirmation,
    set_pix_key,
    set_pix_modal,
    set_policy,
    snapshot,
)
from ..version import PRODUCT_NAME, PRODUCT_VERSION
from ..agent import chat as agent_chat
from ..agent.tools import build_tools

HERE = Path(__file__).resolve().parent
CONSOLE_LABEL = "v1.0 - Saulo Catharino"
CONSOLE_AUTHOR = "Saulo Catharino"
DB_PATH: Path = resolve_db_path()
SERVER_STARTED_AT = int(time.time() * 1000)

STATUS_LABELS = {
    "draft": "Rascunho",
    "quoted": "Orçado",
    "awaiting_payment": "Aguardando pagamento",
    "paid_confirmed": "Pago",
    "dispatched": "Aceito",
    "in_production": "Em preparo",
    "ready": "Pronto",
    "out_for_delivery": "Saiu para entrega",
    "delivered": "Entregue",
    "picked_up": "Retirado",
    "canceled": "Cancelado",
    "refunded": "Estornado",
}
OUTBOX_LABELS = {
    "queued": "Não respondida",
    "inserting": "Preparando",
    "inserted": "No campo",
    "sent": "Enviada",
    "blocked": "Bloqueada",
    "canceled": "Descartada",
    "expired": "Expirada",
}
THEME_LABELS = {
    "pedido": "Pedido",
    "pagamento": "Pagamento",
    "producao": "Produção",
    "entrega": "Entrega",
    "suporte": "Suporte",
    "posvenda": "Pós-venda",
}
CHANNEL_LABELS = {"whatsapp": "WhatsApp", "panel": "Painel", "qr": "QR Code", "phone": "Telefone"}
PAID_STATUSES = {
    "paid_confirmed", "dispatched", "in_production", "ready", "out_for_delivery", "delivered", "picked_up"
}


class DemoError(RuntimeError):
    pass


def _conn() -> sqlite3.Connection:
    conn = open_db(DB_PATH)
    migrate(conn)
    return conn


def _now() -> int:
    return int(time.time() * 1000)


def _today_start() -> int:
    return int(datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)


# ── leitura ──────────────────────────────────────────────────────────────────
def _orders(conn: sqlite3.Connection, mode: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT o.*, c.name AS customer, c.phone_e164 AS phone
           FROM orders o JOIN customers c ON c.id = o.customer_id
           ORDER BY o.created_at DESC LIMIT 100"""
    ).fetchall()
    orders: list[dict[str, Any]] = []
    for row in rows:
        items = [
            dict(item)
            for item in conn.execute(
                "SELECT name_snapshot AS name, qty, unit_price_cents, notes, station_id, created_at FROM order_items WHERE order_id = ?",
                (row["id"],),
            )
        ]
        events = []
        for event in conn.execute(
            """SELECT from_status, to_status, actor, ts, meta_json
               FROM order_events WHERE order_id = ? ORDER BY ts""",
            (row["id"],),
        ):
            entry = dict(event)
            raw_meta = entry.pop("meta_json", None)
            try:
                entry["meta"] = json.loads(raw_meta) if raw_meta else None
            except json.JSONDecodeError:
                entry["meta"] = None
            events.append(entry)
        charge = payments.pending_charge(conn, row["id"])
        base = public_base()
        token = row["tracking_token"]
        tracking = {
            "path": f"/track/{token}" if token else None,
            "absolute": f"{base}/track/{token}" if base and token else None,
        }
        actions = []
        manual_available = manual_confirmation_available(conn)
        for target in next_statuses(row["status"]):
            if target == "paid_confirmed":
                if manual_available and row["payment_method"] not in ("cash", "card"):
                    actions.append({"kind": "confirm", "to": target})
                continue
            if target in ("dispatched", "in_production") and row["address_pending"]:
                continue
            actions.append({"kind": "transition", "to": target})
        if row["status"] in ("draft", "quoted", "awaiting_payment"):
            if mode == "mercadopago":
                actions.append({"kind": "charge", "to": None})
            if (
                manual_available
                and row["payment_method"] not in ("cash", "card")
                and not any(item["kind"] == "confirm" for item in actions)
            ):
                actions.append({"kind": "confirm", "to": "paid_confirmed"})
        receivable = row["payment_status"] == "pending" and (
            row["status"] in (
                "awaiting_payment",
                "dispatched",
                "in_production",
                "ready",
                "out_for_delivery",
            )
            or (
                row["status"] in ("draft", "quoted")
                and row["payment_method"] in ("pix_static", "cash", "card")
            )
        )
        faturado = row["payment_status"] == "confirmed"
        adjustment = next(
            (
                event["meta"]
                for event in reversed(events)
                if event.get("meta") and event["meta"].get("adjustment") == "discount"
            ),
            None,
        )
        customer_methods = payment_methods.methods_for_customer(
            conn, row["customer_id"]
        )
        address = order_address.address_for_order(conn, row["id"])
        orders.append(
            {
                "id": row["id"],
                "number": row["number"],
                "customer": row["customer"],
                "phone": row["phone"],
                "payment_methods": customer_methods,
                "address": address,
                "channel": row["channel"],
                "status": row["status"],
                "payment_status": row["payment_status"],
                "payment_method": row["payment_method"],
                "fulfillment": row["fulfillment"],
                "address_pending": bool(row["address_pending"]),
                "receivable": receivable,
                "faturado": faturado,
                "total_cents": row["total_cents"],
                "subtotal_cents": row["subtotal_cents"],
                "delivery_fee_cents": row["delivery_fee_cents"],
                "discount_cents": row["discount_cents"],
                "discount_reason": adjustment.get("reason") if adjustment else None,
                "discount_percent": adjustment.get("percent") if adjustment else None,
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "items": items,
                "events": events,
                "actions": actions,
                "charge": payments._charge_public(charge) if charge else None,
                "tracking": tracking,
                "print": printing.latest_job(conn, row["id"]),
                "eta_minutes": row["eta_minutes"],
            }
        )
    return orders


def _themes(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT t.slug, t.name, t.sla_minutes, t.insert_allowed,
                  SUM(CASE WHEN i.status IN ('queued','blocked') THEN 1 ELSE 0 END) AS unanswered,
                  (SELECT body FROM outbox_items x WHERE x.theme_id = t.id ORDER BY x.created_at DESC LIMIT 1) AS latest_body,
                  (SELECT MIN(created_at) FROM outbox_items y WHERE y.theme_id = t.id AND y.status IN ('queued','blocked')) AS oldest_at
           FROM themes t LEFT JOIN outbox_items i ON i.theme_id = t.id
           GROUP BY t.id ORDER BY t.priority"""
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["label"] = THEME_LABELS.get(item["slug"], item["name"])
        result.append(item)
    return result


def _outbox(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT i.id, i.body, i.status, i.priority, i.created_at, i.order_id,
                  t.slug AS theme, c.name AS customer, c.phone_e164 AS phone,
                  o.number AS order_number
           FROM outbox_items i
           JOIN themes t ON t.id = i.theme_id
           JOIN customers c ON c.id = i.customer_id
           LEFT JOIN orders o ON o.id = i.order_id
           ORDER BY i.created_at DESC LIMIT 200"""
    ).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["theme_label"] = THEME_LABELS.get(item["theme"], item["theme"])
        item["status_label"] = OUTBOX_LABELS.get(item["status"], item["status"])
        result.append(item)
    return result


def _catalog(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    categories = conn.execute("SELECT id, name, sort FROM categories ORDER BY sort").fetchall()
    result = []
    for category in categories:
        items = conn.execute(
            """SELECT i.id, i.external_id, i.name, i.price_cents, i.description,
                      i.active, s.name AS station, i.image_url
               FROM items i LEFT JOIN stations s ON s.id = i.station_id
               WHERE i.category_id = ? ORDER BY i.sort, i.name""",
            (category["id"],),
        ).fetchall()
        result.append(
            {
                "id": category["id"],
                "name": category["name"],
                "items": [dict(item) for item in items],
            }
        )
    return result


def _menu_context(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    menu: list[dict[str, Any]] = []
    for category in _catalog(conn)[:8]:
        items = []
        for item in category["items"]:
            if not item.get("active"):
                continue
            items.append(
                {
                    "id": item["id"],
                    "name": item["name"],
                    "price_cents": item["price_cents"],
                    "description": (item.get("description") or "")[:180],
                    "image": bool(item.get("image_url")),
                }
            )
        if items:
            menu.append({"category": category["name"], "items": items[:14]})
    return menu


def _order_context(conn: sqlite3.Connection, customer_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """SELECT id, status, subtotal_cents, delivery_fee_cents, discount_cents,
                  total_cents, payment_method, payment_status
           FROM orders
           WHERE customer_id = ? AND status NOT IN ('delivered','picked_up','canceled','refunded')
           ORDER BY created_at DESC LIMIT 1""",
        (customer_id,),
    ).fetchone()
    if row is None:
        return None
    items = conn.execute(
        """SELECT name_snapshot, qty, unit_price_cents, notes
           FROM order_items WHERE order_id = ? ORDER BY created_at""",
        (row["id"],),
    ).fetchall()
    discount = None
    for event in conn.execute(
        """SELECT meta_json FROM order_events
           WHERE order_id = ? AND meta_json IS NOT NULL
           ORDER BY ts DESC""",
        (row["id"],),
    ):
        try:
            meta = json.loads(event["meta_json"])
        except (TypeError, json.JSONDecodeError):
            continue
        if meta.get("adjustment") == "discount":
            discount = meta
            break
    address = order_address.address_for_order(conn, row["id"])
    timing = order_timing.delivery_estimate(conn, row["id"])
    return {
        "status": row["status"],
        "tempo_estimado_minutos": timing["estimate_minutes"] if timing else None,
        "tempo_decorrido_minutos": timing["elapsed_minutes"] if timing else None,
        "tempo_restante_minutos": timing["remaining_minutes"] if timing else None,
        "previsao_entrega": timing["label"] if timing else None,
        "endereco": address,
        "endereco_formatado": order_address.format_address(address, separator=", ")
        if address
        else None,
        "desconto_aplicado": (
            {
                "total_anterior": (
                    cents_to_brl(int(discount["previous_total_cents"]))
                    if discount.get("previous_total_cents") is not None
                    else None
                ),
                "total_atual": cents_to_brl(row["total_cents"]),
                "motivo": discount.get("reason"),
                "percent": discount.get("percent"),
            }
            if discount
            else None
        ),
        "itens": [
            {
                "nome": item["name_snapshot"],
                "qtd": item["qty"],
                "preco": cents_to_brl(item["unit_price_cents"]),
                "observacao": item["notes"],
            }
            for item in items
        ],
        "subtotal": cents_to_brl(row["subtotal_cents"]),
        "entrega": cents_to_brl(row["delivery_fee_cents"]),
        "desconto": cents_to_brl(row["discount_cents"]),
        "total": cents_to_brl(row["total_cents"]),
        "forma_pagamento": row["payment_method"],
        "pagamento": row["payment_status"],
    }


def _resolve_items(conn: sqlite3.Connection, item_ids: list[str]) -> list[dict[str, Any]]:
    ids = [str(item) for item in item_ids if str(item).strip()][:12]
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"""SELECT i.id, i.name, i.price_cents, i.description, i.image_url,
                   c.name AS category
            FROM items i JOIN categories c ON c.id = i.category_id
            WHERE i.id IN ({placeholders})""",
        ids,
    ).fetchall()
    order = {item_id: index for index, item_id in enumerate(ids)}
    items = [dict(row) for row in rows]
    items.sort(key=lambda item: order.get(item["id"], 999))
    return items


def _activity(orders: list[dict[str, Any]], messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    feed: list[dict[str, Any]] = []
    for order in orders[:20]:
        feed.append(
            {
                "kind": "order",
                "title": f"Pedido #{order['number']}",
                "detail": f"{order['customer']} · {STATUS_LABELS.get(order['status'], order['status'])}",
                "at": order["created_at"],
            }
        )
    for message in messages[:20]:
        feed.append(
            {
                "kind": "message",
                "title": f"{message['theme_label']} · {message['customer']}",
                "detail": message["body"][:90],
                "at": message["created_at"],
            }
        )
    feed.sort(key=lambda entry: entry["at"], reverse=True)
    return feed[:14]


def app_data(conn: sqlite3.Connection) -> dict[str, Any]:
    policy = get_policy(conn)
    orders = _orders(conn, policy.mode)
    themes = _themes(conn)
    messages = _outbox(conn)
    catalog = _catalog(conn)
    start = _today_start()

    today = conn.execute(
        "SELECT COUNT(*) AS n FROM orders WHERE created_at >= ?", (start,)
    ).fetchone()
    paid_today = conn.execute(
        f"""SELECT COUNT(*) AS n, COALESCE(SUM(total_cents), 0) AS total
            FROM orders WHERE created_at >= ? AND payment_status = 'confirmed'
              AND status IN ({','.join('?' * len(PAID_STATUSES))})""",
        (start, *PAID_STATUSES),
    ).fetchone()
    awaiting = conn.execute(
        "SELECT COUNT(*) AS n, COALESCE(SUM(total_cents), 0) AS total FROM orders WHERE status = 'awaiting_payment'"
    ).fetchone()
    in_production = conn.execute(
        "SELECT COUNT(*) AS n FROM orders WHERE status = 'in_production' AND address_pending = 0"
    ).fetchone()
    new_orders = conn.execute(
        "SELECT COUNT(*) AS n FROM orders WHERE status IN ('paid_confirmed','dispatched') AND address_pending = 0"
    ).fetchone()
    unanswered = sum(1 for message in messages if message["status"] in ("queued", "blocked"))
    oldest = min(
        (message["created_at"] for message in messages if message["status"] in ("queued", "blocked")),
        default=None,
    )

    total_orders = conn.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"]
    seed_orders = conn.execute("SELECT COUNT(*) AS n FROM orders WHERE created_by = 'seed'").fetchone()["n"]
    schema = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()["v"]

    pipeline = []
    for status in ORDER_STATUSES:
        count = sum(1 for order in orders if order["status"] == status)
        pipeline.append({"status": status, "label": STATUS_LABELS[status], "count": count})

    charges = [
        dict(row)
        for row in conn.execute(
            "SELECT id, status, amount_cents, created_at, copy_paste FROM payment_charges ORDER BY created_at DESC LIMIT 20"
        )
    ]

    expense_window = conn.execute(
        "SELECT COUNT(*) AS n, COALESCE(SUM(amount_cents), 0) AS total FROM expenses WHERE date >= ?",
        (_now() - 30 * 86_400_000,),
    ).fetchone()
    expense_pending_pj = conn.execute(
        "SELECT COUNT(*) AS n FROM expenses WHERE category_id IS NULL AND person_type = 'pj'"
    ).fetchone()["n"]
    receivable_orders = [order for order in orders if order.get("receivable")]
    store_row = conn.execute(
        "SELECT value FROM settings WHERE key = 'store.name'"
    ).fetchone()
    store_name = (
        str(store_row["value"]).strip()
        if store_row is not None and str(store_row["value"]).strip()
        else "Restaurante do Joao"
    )

    return {
        "product": PRODUCT_NAME,
        "version": PRODUCT_VERSION,
        "console": {"label": CONSOLE_LABEL, "author": CONSOLE_AUTHOR},
        "demo": total_orders > 0 and total_orders == seed_orders,
        "store": {"name": store_name},
        "db": {"path": str(DB_PATH), "schema_version": schema},
        "metrics": {
            "today_orders": today["n"],
            "today_revenue_cents": paid_today["total"],
            "average_ticket_cents": (paid_today["total"] // paid_today["n"]) if paid_today["n"] else 0,
            "in_production": in_production["n"],
            "new_orders": new_orders["n"],
            "drafts": sum(1 for order in orders if order["status"] in ("draft", "quoted")),
            "awaiting_payment": awaiting["n"],
            "awaiting_value_cents": awaiting["total"],
            "receivable": len(receivable_orders),
            "receivable_cents": sum(int(order["total_cents"]) for order in receivable_orders),
            "unanswered": unanswered,
            "oldest_unanswered_at": oldest,
        },
        "pipeline": pipeline,
        "orders": orders,
        "themes": themes,
        "outbox": messages,
        "catalog": catalog,
        "payments": {
            "policy": snapshot(conn),
            "charges": charges,
        },
        "mp": mp_panel.stats(conn, days=30),
        "printing": printing.config(conn),
        "kitchen": kitchen_settings.snapshot(conn),
        "auto_reply": {
            **whatsapp_settings.snapshot(conn),
            "llm_ready": ai_settings.ready(conn),
        },
        "whatsapp": whatsapp_inbound.overview(conn),
        "ai": ai_settings.snapshot(conn),
        "features": {"order_detect": True, "menu_assistant": True},
        "expenses": {
            "month_count": expense_window["n"],
            "month_cents": expense_window["total"],
            "uncategorized_pj": expense_pending_pj,
        },
        "notifications": {"unread": unread_count(conn)},
        "activity": _activity(orders, messages),
        "generated_at": _now(),
    }


# ── demonstração ────────────────────────────────────────────────────────────
CATALOG = {
    "stations": [("st_cozinha", "Cozinha", "cozinha"), ("st_bar", "Bar", "bar"), ("st_expedicao", "Expedição", "expedicao")],
    "categories": [
        ("cat_burgers", "Hambúrgueres"),
        ("cat_pizzas", "Pizzas"),
        ("cat_japonesa", "Japonesa"),
        ("cat_bebidas", "Bebidas"),
        ("cat_sobremesas", "Sobremesas"),
    ],
    "items": [
        ("it_xburger", "cat_burgers", "X-Burguer", 1890, "Pão brioche, carne 160g, cheddar e bacon", "st_cozinha"),
        ("it_batata", "cat_burgers", "Batata grande", 1200, "Porção com cheddar e bacon", "st_cozinha"),
        ("it_combo", "cat_burgers", "Combo casal", 6900, "2 burgers + 2 batatas + 2 refrigerantes", "st_cozinha"),
        ("it_marguerita", "cat_pizzas", "Pizza marguerita", 4200, "Molho, muçarela e manjericão", "st_cozinha"),
        ("it_calabresa", "cat_pizzas", "Pizza calabresa", 4600, "Calabresa, cebola e orégano", "st_cozinha"),
        ("it_yakisoba", "cat_japonesa", "Yakisoba", 3200, "Macarrão, legumes e frango", "st_cozinha"),
        ("it_sushi", "cat_japonesa", "Combinado 20 peças", 8800, "Seleção do chef", "st_cozinha"),
        ("it_coca", "cat_bebidas", "Coca-Cola 350ml", 700, "Lata", "st_bar"),
        ("it_suco", "cat_bebidas", "Suco de laranja 500ml", 900, "Natural", "st_bar"),
        ("it_acai", "cat_sobremesas", "Açaí 500ml", 2400, "Com granola e banana", "st_cozinha"),
        ("it_pudim", "cat_sobremesas", "Pudim", 1200, "Fatia", "st_cozinha"),
    ],
}


def _insert_catalog(conn: sqlite3.Connection) -> None:
    now = _now()
    for station_id, name, slug in CATALOG["stations"]:
        conn.execute(
            "INSERT INTO stations (id, name, slug, kind, active, sort, created_at, updated_at) VALUES (?, ?, ?, ?, 1, 0, ?, ?)",
            (station_id, name, slug, "kitchen" if slug != "bar" else "bar", now, now),
        )
    for index, (category_id, name) in enumerate(CATALOG["categories"]):
        conn.execute(
            "INSERT INTO categories (id, name, slug, sort, active, created_at, updated_at) VALUES (?, ?, ?, ?, 1, ?, ?)",
            (category_id, name, category_id, index, now, now),
        )
    for index, (item_id, category_id, name, price, description, station_id) in enumerate(CATALOG["items"]):
        conn.execute(
            """INSERT INTO items (id, category_id, name, description, price_cents, station_id, active, sort, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)""",
            (item_id, category_id, name, description, price, station_id, index, now, now),
        )


DEMO = [
    ("Maria Souza", "+55 21 98888-1111", "panel", "draft", 2, [("Pizza marguerita", 4200, 1)], 0),
    ("Joao Silva", "+55 11 99999-0000", "whatsapp", "awaiting_payment", 8, [("X-Burguer", 1890, 2), ("Batata grande", 1200, 1)], 500),
    ("Maria Souza", "+55 21 98888-1111", "whatsapp", "paid_confirmed", 18, [("Yakisoba", 3200, 1)], 700),
    ("Joao Silva", "+55 11 99999-0000", "qr", "in_production", 32, [("Combo casal", 6900, 1)], 800),
    ("Maria Souza", "+55 21 98888-1111", "whatsapp", "ready", 45, [("Açaí 500ml", 2400, 1)], 500),
    ("Joao Silva", "+55 11 99999-0000", "whatsapp", "out_for_delivery", 62, [("Combinado 20 peças", 8800, 1)], 900),
    ("Maria Souza", "+55 21 98888-1111", "panel", "delivered", 95, [("X-Burguer", 1890, 1), ("Coca-Cola 350ml", 700, 1)], 500),
    ("Joao Silva", "+55 11 99999-0000", "phone", "canceled", 120, [("Pizza calabresa", 4600, 1)], 0),
]


def _advance(conn: sqlite3.Connection, order: dict[str, Any], target: str) -> None:
    if target == "draft":
        return
    if target == "canceled":
        transition_order(conn, order["id"], "canceled", actor="human", actor_ref="admin")
        return
    transition_order(conn, order["id"], "quoted", actor="human")
    if target == "quoted":
        return
    transition_order(conn, order["id"], "awaiting_payment", actor="human")
    if target == "awaiting_payment":
        return
    confirm_payment(
        conn,
        order["id"],
        amount_cents=order["total_cents"],
        method="pix_static",
        actor="human",
        actor_ref="admin",
        source="admin_declaration",
        payload_hash="demo",
    )
    if target == "paid_confirmed":
        return
    transition_order(conn, order["id"], "dispatched", actor="human")
    if target == "dispatched":
        return
    transition_order(conn, order["id"], "in_production", actor="human")
    if target == "in_production":
        return
    for step in ("ready", "out_for_delivery", "delivered"):
        transition_order(conn, order["id"], step, actor="human")  # type: ignore[arg-type]
        if step == target:
            return


def seed_demo(conn: sqlite3.Connection) -> dict[str, Any]:
    now = _now()
    _insert_catalog(conn)
    customers: dict[str, dict[str, Any]] = {}
    for name, phone, *_ in DEMO:
        if name not in customers:
            customers[name] = outbox.ensure_customer(conn, phone, name)

    created = []
    for name, phone, channel, status, ago, items, fee in DEMO:
        order = create_order(
            conn,
            customer_id=customers[name]["id"],
            channel=channel,
            items=[{"name": item, "unit_price_cents": price, "qty": qty} for item, price, qty in items],
            delivery_fee_cents=fee,
            created_by="seed",
        )
        _advance(conn, order, status)
        created_at = now - ago * 60_000
        conn.execute(
            "UPDATE orders SET created_at = ?, updated_at = ? WHERE id = ?",
            (created_at, created_at, order["id"]),
        )
        created.append((order, status, created_at))

    by_status = {status: order for order, status, _ in created}
    joao = customers["Joao Silva"]["id"]
    maria = customers["Maria Souza"]["id"]

    messages = [
        ("pagamento", by_status["awaiting_payment"], joao, "Oi, Joao! Pode enviar o comprovante do Pix?", 5, "queued"),
        ("producao", by_status["paid_confirmed"], maria, "Pagamento confirmado! Seu pedido entrou na cozinha.", 16, "queued"),
        ("entrega", by_status["ready"], maria, "Seu pedido esta pronto. Ja vamos despachar.", 12, "queued"),
        ("entrega", by_status["out_for_delivery"], joao, f"Pedido #{by_status['out_for_delivery']['number']}: saiu para entrega. Previsão: 40 min.", 55, "queued"),
        ("suporte", None, joao, "Oi! Podemos ajudar com alguma coisa?", 30, "blocked"),
        ("pedido", by_status["draft"], maria, "Vi que voce comecou um pedido. Quer ajuda para finalizar?", 40, "sent"),
        ("posvenda", by_status["delivered"], maria, "Como foi seu pedido? Sua opiniao ajuda muito.", 80, "sent"),
    ]
    for theme, order, customer_id, body, ago, status in messages:
        item = outbox.enqueue(
            conn,
            theme=theme,
            customer_id=customer_id,
            order_id=order["id"] if order else None,
            body=body,
        )
        if status in ("sent", "blocked"):
            outbox.mark_inserting(conn, item["id"], actor="human")
            if status == "sent":
                outbox.mark_inserted(conn, item["id"], actor="human")
                outbox.mark_sent(conn, item["id"], "manual", actor="human")
            else:
                outbox.mark_blocked(conn, item["id"], "composer_not_empty", actor="human")
        created_at = now - ago * 60_000
        conn.execute(
            "UPDATE outbox_items SET created_at = ?, updated_at = ? WHERE id = ?",
            (created_at, created_at, item["id"]),
        )

    mp_panel.seed_demo_transactions(conn)

    return {"seeded": True, "orders": len(DEMO), "messages": len(messages)}


def reset_demo(conn: sqlite3.Connection) -> dict[str, Any]:
    real = conn.execute("SELECT COUNT(*) AS n FROM orders WHERE created_by <> 'seed'").fetchone()["n"]
    if real:
        raise DemoError("o banco tem pedidos reais; a demonstração não sobrescreve operação")
    with transaction(conn):
        conn.execute("DELETE FROM mp_transactions WHERE source = 'demo'")
        conn.execute("DELETE FROM notifications WHERE kind = 'mp_pix' AND ref LIKE 'demo_%'")
        for table in (
            "payment_events",
            "payment_charges",
            "outbox_events",
            "outbox_items",
            "order_events",
            "payments",
            "order_items",
            "orders",
            "whatsapp_threads",
            "customers",
            "item_tags",
            "availability",
            "item_modifier_groups",
            "modifiers",
            "modifier_groups",
            "items",
            "categories",
            "stations",
        ):
            conn.execute(f"DELETE FROM {table}")
    return seed_demo(conn)


def purge_demo(conn: sqlite3.Connection) -> dict[str, Any]:
    """Remove tudo que veio de demonstração, sem recriar nada."""
    seed_orders = [
        row["id"] for row in conn.execute("SELECT id FROM orders WHERE created_by = 'seed'")
    ]
    removed = {"orders": len(seed_orders), "transactions": 0, "notifications": 0}
    with transaction(conn):
        for table in (
            "payment_events",
            "payment_charges",
            "order_events",
            "payments",
            "order_items",
        ):
            for order_id in seed_orders:
                conn.execute(f"DELETE FROM {table} WHERE order_id = ?", (order_id,))
        for order_id in seed_orders:
            conn.execute("DELETE FROM outbox_items WHERE order_id = ?", (order_id,))
        conn.execute(
            "DELETE FROM outbox_events WHERE item_id NOT IN (SELECT id FROM outbox_items)"
        )
        for order_id in seed_orders:
            conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))

        removed["transactions"] = conn.execute(
            "DELETE FROM mp_transactions WHERE source = 'demo'"
        ).rowcount
        removed["notifications"] = conn.execute(
            "DELETE FROM notifications WHERE kind = 'mp_pix' AND ref LIKE 'demo_%'"
        ).rowcount

        remaining = conn.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"]
        if not remaining:
            for table in (
                "outbox_events",
                "outbox_items",
                "whatsapp_threads",
                "customers",
                "item_tags",
                "availability",
                "item_modifier_groups",
                "modifiers",
                "modifier_groups",
                "items",
                "categories",
                "print_jobs",
                "print_templates",
                "stations",
            ):
                conn.execute(f"DELETE FROM {table}")
            removed["catalog"] = True
        else:
            keep = "SELECT DISTINCT customer_id FROM orders WHERE customer_id IS NOT NULL"
            conn.execute(f"DELETE FROM outbox_items WHERE customer_id NOT IN ({keep})")
            conn.execute(
                "DELETE FROM outbox_events WHERE item_id NOT IN (SELECT id FROM outbox_items)"
            )
            conn.execute(f"DELETE FROM whatsapp_threads WHERE customer_id NOT IN ({keep})")
            conn.execute(f"DELETE FROM customers WHERE id NOT IN ({keep})")
            removed["catalog"] = False

    return {**removed, "remaining_orders": remaining}


# ── ações ───────────────────────────────────────────────────────────────────
def _transition(conn: sqlite3.Connection, order_id: str, target: str) -> dict[str, Any]:
    if target == "paid_confirmed":
        raise ValueError("confirme o pagamento pela ação de pagamento")
    if target in ("canceled", "refunded"):
        raise ValueError("use a ação de cancelamento ou estorno")
    current = get_order(conn, order_id)
    if (
        current is not None
        and target in ("dispatched", "in_production")
        and current["address_pending"]
    ):
        raise ValueError("informe o endereço antes de iniciar a cozinha")
    order = transition_order(conn, order_id, target, actor="human")  # type: ignore[arg-type]
    notice = notify_transition(conn, order_id, target)
    if target in ("dispatched", "in_production"):
        try:
            printing.on_order_new(conn, order_id)
        except Exception:  # noqa: BLE001
            pass
    if (
        target in ("delivered", "picked_up")
        and order["payment_status"] == "pending"
        and order["payment_method"] in ("cash", "card")
    ):
        try:
            order = order_delivery.settle(conn, order_id, actor_ref="entrega confirmada")
        except DeliveryPaymentError:
            pass
    return {
        "ok": True,
        "status": order["status"],
        "payment_status": order["payment_status"],
        "notice": bool(notice),
    }


def _confirm(conn: sqlite3.Connection, order_id: str, body: dict[str, Any]) -> dict[str, Any]:
    declared_by = str(body.get("declared_by") or "admin")
    declaration = str(body.get("declaration") or "Pagamento confirmado pelo administrador.")
    method = str(body.get("method") or "pix_static")
    order = payments.declare_paid(
        conn,
        order_id,
        declared_by=declared_by,
        declaration=declaration,
        method=method,
    )
    return {"ok": True, "status": order["status"]}


def _charge(conn: sqlite3.Connection, order_id: str) -> dict[str, Any]:
    charge = payments.create_charge(conn, order_id)
    return {"ok": True, "charge": charge}


def _adjust(conn: sqlite3.Connection, order_id: str, body: dict[str, Any]) -> dict[str, Any]:
    reason = str(body.get("reason") or "").strip() or None
    percent = body.get("percent")
    final_total = body.get("total")
    if final_total is None:
        final_total = body.get("final_total")
    discount = body.get("discount")
    discount_cents = body.get("discount_cents")

    kwargs: dict[str, Any] = {}
    if percent not in (None, ""):
        kwargs["percent"] = str(percent)
    elif final_total not in (None, ""):
        kwargs["final_total_cents"] = brl_to_cents(str(final_total))
    elif discount_cents not in (None, ""):
        kwargs["discount_cents"] = int(discount_cents)
    elif discount not in (None, ""):
        raw = str(discount).strip()
        if raw.endswith("%"):
            kwargs["percent"] = raw
        else:
            kwargs["discount_cents"] = brl_to_cents(raw)
    else:
        raise OrderAdjustError("informe o desconto em % ou o valor final")

    result = payments.adjust_order(
        conn, order_id, reason=reason, actor_ref="atendente", **kwargs
    )
    updated = result["order"]
    return {
        "ok": True,
        "order_id": order_id,
        "status": updated["status"],
        "subtotal_cents": updated["subtotal_cents"],
        "delivery_fee_cents": updated["delivery_fee_cents"],
        "discount_cents": updated["discount_cents"],
        "discount_reason": reason,
        "total_cents": updated["total_cents"],
        "charge": result["charge"],
        "charge_changed": result["charge_changed"],
        "charge_error": result["charge_error"],
    }


def _refresh_charge(conn: sqlite3.Connection, charge_id: str) -> dict[str, Any]:
    charge = payments.refresh_charge(conn, charge_id)
    return {"ok": True, "charge": charge}


def _prepare(conn: sqlite3.Connection, item_id: str) -> dict[str, Any]:
    outbox.mark_inserting(conn, item_id, actor="human")
    item = outbox.mark_inserted(conn, item_id, actor="human")
    return {"ok": True, "status": item["status"], "body": item["body"]}


def _sent(conn: sqlite3.Connection, item_id: str) -> dict[str, Any]:
    item = outbox.mark_sent(conn, item_id, "manual", actor="human")
    return {"ok": True, "status": item["status"]}


def _cancel_message(conn: sqlite3.Connection, item_id: str, body: dict[str, Any]) -> dict[str, Any]:
    item = outbox.cancel_item(conn, item_id, str(body.get("reason") or "descartada pelo operador"), actor="human")
    return {"ok": True, "status": item["status"]}


def _set_policy(conn: sqlite3.Connection, body: dict[str, Any]) -> dict[str, Any]:
    mode = str(body.get("mode") or "manual")
    allow = body.get("allow_admin_declaration")
    admins = body.get("admin_ids")
    policy = set_policy(
        conn,
        mode=mode,
        allow_admin_declaration=None if allow is None else bool(allow),
        admin_ids=list(admins) if isinstance(admins, list) else None,
    )
    if "pix_key" in body:
        set_pix_key(conn, str(body.get("pix_key") or ""))
    if "manual_confirmation" in body:
        set_manual_confirmation(conn, bool(body.get("manual_confirmation")))
    return {
        "ok": True,
        "mode": policy.mode,
        "allow_admin_declaration": policy.allow_admin_declaration,
        "pix_key": snapshot(conn)["pix_key"],
        "manual_confirmation": snapshot(conn)["manual_confirmation"],
    }


def _set_mp(conn: sqlite3.Connection, body: dict[str, Any]) -> dict[str, Any]:
    token = str(body.get("access_token") or "")
    policy = configure_mercadopago(conn, access_token=token, sandbox=bool(body.get("sandbox")))
    return {"ok": True, "configured": policy.mp_configured, "hint": policy.mp_hint}


def _set_pix_modal(conn: sqlite3.Connection, body: dict[str, Any]) -> dict[str, Any]:
    policy = set_pix_modal(conn, bool(body.get("enabled")))
    return {"ok": True, "pix_modal": policy.pix_modal}


def _expense_date(value: Any) -> int:
    if isinstance(value, (int, float)) and value > 10**11:
        return int(value)
    text = str(value or "").strip()
    if text.isdigit() and len(text) >= 13:
        return int(text)
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return int(datetime.strptime(text, fmt).timestamp() * 1000)
        except ValueError:
            continue
    return _now()


def _expense_environment(conn: sqlite3.Connection) -> str:
    return "test" if get_policy(conn).mp_sandbox else "production"


def _expense_filters(body: dict[str, Any]) -> dict[str, Any]:
    def clean(value: Any) -> str | None:
        text = str(value or "").strip()
        return None if text in ("", "all") else text

    try:
        days = int(body.get("days") or 30)
    except (TypeError, ValueError):
        days = 30
    return {
        "days": days,
        "person": clean(body.get("person")),
        "category": clean(body.get("category")),
        "query": clean(body.get("query")),
    }


def _create_expense(conn: sqlite3.Connection, body: dict[str, Any]) -> dict[str, Any]:
    expenses.create_manual(
        conn,
        description=str(body.get("description") or ""),
        amount_cents=int(body.get("amount_cents") or 0),
        date_ms=_expense_date(body.get("date")),
        category_id=body.get("category_id") or None,
        vendor_id=body.get("vendor_id") or None,
        vendor_name=body.get("vendor_name") or None,
        vendor_document=body.get("vendor_document") or None,
        person_type=body.get("person_type") or None,
        notes=body.get("notes") or None,
        environment=_expense_environment(conn),
        create_rule=bool(body.get("create_rule")),
    )
    return {"ok": True, **expenses.stats(conn, **_expense_filters(body))}


def _classify_expense(conn: sqlite3.Connection, expense_id: str, body: dict[str, Any]) -> dict[str, Any]:
    expenses.classify(
        conn,
        expense_id,
        category_id=body.get("category_id") or None,
        vendor_id=body.get("vendor_id") or None,
        vendor_name=body.get("vendor_name") or None,
        vendor_document=body.get("vendor_document") or None,
        person_type=body.get("person_type") or None,
        notes=body.get("notes") or None,
        create_rule=bool(body.get("create_rule")),
    )
    return {"ok": True, **expenses.stats(conn, **_expense_filters(body))}


def _import_expenses(conn: sqlite3.Connection, body: dict[str, Any]) -> dict[str, Any]:
    result = expense_import.import_report(
        conn,
        str(body.get("content_base64") or ""),
        environment=_expense_environment(conn),
    )
    return {
        "ok": True,
        "result": result,
        **expenses.stats(conn, **_expense_filters(body)),
    }


def simulate_pix(
    conn: sqlite3.Connection,
    *,
    amount_cents: int | None = None,
    order_id: str | None = None,
) -> dict[str, Any]:
    now = _now()
    if order_id:
        order = get_order(conn, order_id)
        if order is None:
            raise ValueError("pedido não encontrado")
        if order["payment_status"] != "pending":
            raise ValueError("pedido já está pago")
        if order["status"] not in (
            "draft",
            "quoted",
            "awaiting_payment",
            "dispatched",
            "in_production",
            "ready",
            "out_for_delivery",
        ):
            raise ValueError("pedido não aceita simulação")
        amount = int(order["total_cents"])
    else:
        amount = int(amount_cents or 2590)
    if amount <= 0:
        raise ValueError("valor inválido")
    fee = int(round(amount * 0.0099))
    transaction_id = f"demo_live_{uuid7(now)[:8]}"
    conn.execute(
        """INSERT INTO mp_transactions
           (id, status, status_detail, amount_cents, fee_cents, net_cents, currency,
            description, external_reference, order_id, payer_email, payment_method,
            date_created, date_approved, source, environment, raw_hash, synced_at)
           VALUES (?, 'approved', 'accredited', ?, ?, ?, 'BRL', 'Simulação de Pix', NULL, NULL,
                   'demo@exemplo.com', 'pix', ?, ?, 'demo', 'demo', ?, ?)""",
        (transaction_id, amount, fee, amount - fee, now, now, transaction_id, now),
    )
    alert = add_alert(
        conn,
        kind="mp_pix",
        ref=transaction_id,
        title="Pix recebido",
        body=f"{cents_to_brl(amount)} · Simulação de Pix · sem vínculo",
        payload={
            "transaction_id": transaction_id,
            "amount_cents": amount,
            "order_number": None,
            "description": "Simulação de Pix",
            "payer_name": None,
            "payer_document": None,
            "payer_document_type": None,
            "payer_email": None,
            "payer_phone": None,
            "payer_bank": None,
            "payer_id": None,
        },
    )
    return {"ok": True, "transaction_id": transaction_id, "notification": alert}


def _geocode_loop() -> None:
    while True:
        conn = None
        try:
            conn = _conn()
            result = map_geocode.geocode_missing(conn, limit=5)
            if result["updated"]:
                print(
                    f"[mapa] {result['updated']} endereço(s) com coordenadas",
                    flush=True,
                )
        except Exception as error:  # noqa: BLE001
            print(f"[mapa] {str(error)[:120]}", flush=True)
        finally:
            if conn is not None:
                conn.close()
        time.sleep(120)


def _correction_loop() -> None:
    while True:
        conn = None
        try:
            conn = _conn()
            created = order_correction.alert_issues(conn)
            if created:
                print(
                    f"[correção] {created} total(is) para conferir",
                    flush=True,
                )
        except Exception as error:  # noqa: BLE001
            print(f"[correção] {str(error)[:120]}", flush=True)
        finally:
            if conn is not None:
                conn.close()
        time.sleep(60)


def _mp_poll_loop() -> None:
    interval = max(5, int(os.environ.get("ANOTA_MP_POLL_SECONDS", "10")))
    while True:
        conn = None
        try:
            conn = _conn()
            policy = get_policy(conn)
            if policy.mp_configured:
                mp_panel.sync(conn, days=1, notify_since=SERVER_STARTED_AT)
                pending = conn.execute(
                    "SELECT id, order_id FROM payment_charges WHERE status = 'pending'"
                ).fetchall()
                for charge in pending:
                    try:
                        result = payments.refresh_charge(conn, charge["id"])
                        if result.get("status") == "approved":
                            order = get_order(conn, charge["order_id"])
                            status = order["status"] if order else "pago"
                            print(
                                f"[mp] Pix confirmado; pedido em {status}",
                                flush=True,
                            )
                    except Exception as error:  # noqa: BLE001
                        print(f"[mp] cobrança {charge['id']}: {str(error)[:120]}", flush=True)
        except Exception:
            pass
        finally:
            if conn is not None:
                conn.close()
        time.sleep(interval)


def _informativos_loop() -> None:
    """Informativos e telemetria: consulta o repositório público a cada 30 min."""
    time.sleep(20)
    while True:
        conn = None
        try:
            conn = _conn()
            resultado = informativos.sync(conn)
            if resultado.get("novos"):
                print(
                    f"[informativos] {resultado['novos']} novo(s) na central de notificações",
                    flush=True,
                )
            elif resultado.get("erro"):
                print(f"[informativos] {resultado['erro']}", flush=True)
            try:
                tele = telemetria.tick(conn)
                if tele.get("enviado"):
                    print(
                        f"[telemetria] enviada: {tele.get('pedidos', 0)} pedido(s)",
                        flush=True,
                    )
                elif tele.get("erro"):
                    print(f"[telemetria] {str(tele['erro'])[:120]}", flush=True)
            except Exception as error:  # noqa: BLE001
                print(f"[telemetria] {str(error)[:120]}", flush=True)
        except Exception as error:  # noqa: BLE001
            print(f"[informativos] {str(error)[:120]}", flush=True)
        finally:
            if conn is not None:
                conn.close()
        time.sleep(30 * 60)


TRACK_STEPS = [
    (("paid_confirmed",), "Confirmado"),
    (("dispatched", "in_production"), "Em preparo"),
    (("ready",), "Pronto"),
    (("out_for_delivery",), "Saiu para entrega"),
    (("delivered", "picked_up"), "Entregue"),
]


def tracking_data(conn: sqlite3.Connection, token: str) -> dict[str, Any] | None:
    row = conn.execute(
        """SELECT o.*, c.name AS customer
           FROM orders o JOIN customers c ON c.id = o.customer_id
           WHERE o.tracking_token = ?""",
        (token,),
    ).fetchone()
    if row is None:
        return None

    items = [
        dict(item)
        for item in conn.execute(
            "SELECT name_snapshot AS name, qty, unit_price_cents FROM order_items WHERE order_id = ?",
            (row["id"],),
        )
    ]

    current = -1
    for index, (statuses, _label) in enumerate(TRACK_STEPS):
        if row["status"] in statuses:
            current = index
            break

    terminal = row["status"] in ("canceled", "refunded")
    steps = [
        {
            "label": label,
            "done": (not terminal) and index < current,
            "current": (not terminal) and index == current,
        }
        for index, (_statuses, label) in enumerate(TRACK_STEPS)
    ]

    return {
        "number": row["number"],
        "customer": row["customer"],
        "status": row["status"],
        "status_label": STATUS_LABELS.get(row["status"], row["status"]),
        "eta_minutes": row["eta_minutes"],
        "total_cents": row["total_cents"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "items": items,
        "steps": steps,
        "canceled": terminal,
    }


# ── HTTP ────────────────────────────────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):
    server_version = "anota.aqui/0.2"

    def _json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if self.path.startswith("/api/whatsapp"):
            self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        if self.path.startswith("/api/whatsapp"):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
            self.end_headers()
            return
        self.send_response(404)
        self.end_headers()

    def _file(self, name: str, content_type: str) -> None:
        path = HERE / name
        if not path.exists():
            self._json(404, {"error": f"arquivo ausente: {name}"})
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _image(self, name: str) -> None:
        if not re.fullmatch(r"card-[a-f0-9]{8,32}\.png", name):
            self._json(404, {"error": "imagem inválida"})
            return
        path = whatsapp_menu_card.CARDS / name
        if not path.exists():
            self._json(404, {"error": "imagem não encontrada"})
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _menu_image(self, name: str) -> None:
        if not re.fullmatch(r"[a-f0-9]{32}\.png", name):
            self._json(404, {"error": "imagem inválida"})
            return
        path = menu_assistant.IMAGES / name
        if not path.exists():
            self._json(404, {"error": "imagem não encontrada"})
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path_only = self.path.split("?", 1)[0]
        if self.path.startswith("/api/menu/image/"):
            self._menu_image(self.path.rsplit("/", 1)[-1])
            return
        if self.path.startswith("/api/whatsapp/menu-card/"):
            self._image(self.path.rsplit("/", 1)[-1])
            return
        if path_only in ("/", "/index.html"):
            self._file("index.html", "text/html; charset=utf-8")
            return
        if path_only == "/app.css":
            self._file("app.css", "text/css; charset=utf-8")
            return
        if path_only == "/favicon.svg":
            self._file("favicon.svg", "image/svg+xml")
            return
        if path_only == "/app.js":
            self._file("app.js", "application/javascript; charset=utf-8")
            return
        if path_only == "/vendor/leaflet/leaflet.js":
            self._file("vendor/leaflet/leaflet.js", "application/javascript; charset=utf-8")
            return
        if path_only == "/vendor/leaflet/leaflet.css":
            self._file("vendor/leaflet/leaflet.css", "text/css; charset=utf-8")
            return
        if path_only == "/track.css":
            self._file("track.css", "text/css; charset=utf-8")
            return
        if path_only == "/track.js":
            self._file("track.js", "application/javascript; charset=utf-8")
            return
        if path_only.startswith("/track/"):
            self._file("track.html", "text/html; charset=utf-8")
            return
        if self.path.startswith("/api/track/"):
            token = self.path.rsplit("/", 1)[-1]
            conn = _conn()
            try:
                data = tracking_data(conn, token)
                if data is None:
                    self._json(404, {"error": "pedido não encontrado"})
                else:
                    self._json(200, data)
            finally:
                conn.close()
            return
        if self.path == "/api/app":
            conn = _conn()
            try:
                self._json(200, app_data(conn))
            except Exception as error:  # noqa: BLE001
                self._json(500, {"error": str(error)})
            finally:
                conn.close()
            return
        if path_only == "/api/agent/status":
            conn = _conn()
            try:
                cfg = ai_settings.snapshot(conn)
                if cfg.get("configured"):
                    tools, _ = build_tools(conn)
                    self._json(200, {
                        "ok": True,
                        "disponivel": True,
                        "modo": "deepseek",
                        "configurado": True,
                        "modelo": cfg.get("model"),
                        "provider": cfg.get("provider"),
                        "ferramentas": [tool["function"]["name"] for tool in tools],
                    })
                else:
                    from ..agent import opencode as agent_opencode
                    if agent_opencode.available():
                        self._json(200, {
                            "ok": True,
                            "configurado": False,
                            **agent_opencode.status(),
                        })
                    else:
                        self._json(200, {
                            "ok": True,
                            "disponivel": False,
                            "modo": "nenhum",
                            "configurado": False,
                            "modelo": None,
                            "ferramentas": [],
                            "dica": (
                                "Configure a chave do DeepSeek ou instale o OpenCode "
                                "para conversar com o agente."
                            ),
                        })
            except Exception as error:  # noqa: BLE001
                self._json(500, {"ok": False, "erro": str(error)})
            finally:
                conn.close()
            return
        if path_only == "/api/telemetry/status":
            conn = _conn()
            try:
                self._json(200, {"ok": True, **telemetria.status(conn)})
            except Exception as error:  # noqa: BLE001
                self._json(500, {"ok": False, "erro": f"{type(error).__name__}: {error}"[:400]})
            finally:
                conn.close()
            return
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/notifications":
            params = urllib.parse.parse_qs(parsed.query)
            try:
                limit = int(params.get("limit", ["30"])[0])
            except ValueError:
                limit = 30
            since_raw = params.get("since", [None])[0]
            since = int(since_raw) if since_raw else None
            conn = _conn()
            try:
                self._json(
                    200,
                    {
                        "items": list_alerts(conn, since=since, limit=limit),
                        "unread": unread_count(conn),
                        "server_time": _now(),
                    },
                )
            finally:
                conn.close()
            return
        if parsed.path == "/api/expenses":
            params = urllib.parse.parse_qs(parsed.query)
            try:
                days = int(params.get("days", ["30"])[0])
            except ValueError:
                days = 30
            conn = _conn()
            try:
                self._json(
                    200,
                    expenses.stats(
                        conn,
                        days=days,
                        person=params.get("person", [None])[0],
                        category=params.get("category", [None])[0],
                        query=params.get("query", [None])[0],
                    ),
                )
            except Exception as error:  # noqa: BLE001
                self._json(500, {"error": f"{type(error).__name__}: {error}"})
            finally:
                conn.close()
            return
        if parsed.path == "/api/mp":
            params = urllib.parse.parse_qs(parsed.query)
            try:
                days = int(params.get("days", ["30"])[0])
            except ValueError:
                days = 30
            conn = _conn()
            try:
                self._json(200, mp_panel.stats(conn, days=days))
            except Exception as error:  # noqa: BLE001
                self._json(500, {"error": str(error)})
            finally:
                conn.close()
            return
        if parsed.path == "/api/map":
            params = urllib.parse.parse_qs(parsed.query)
            conn = _conn()
            try:
                self._json(
                    200,
                    map_data.map_points(
                        conn, params.get("filter", ["todo"])[0]
                    ),
                )
            except Exception as error:  # noqa: BLE001
                self._json(500, {"error": str(error)})
            finally:
                conn.close()
            return
        if parsed.path == "/api/indicators":
            params = urllib.parse.parse_qs(parsed.query)
            try:
                days = int(params.get("days", ["30"])[0])
            except ValueError:
                days = 30
            conn = _conn()
            try:
                self._json(200, analytics_kpis.sector_kpis(conn, days=days))
            except Exception as error:  # noqa: BLE001
                self._json(500, {"error": str(error)})
            finally:
                conn.close()
            return
        if parsed.path == "/api/printers":
            conn = _conn()
            try:
                self._json(
                    200,
                    {
                        "items": printing.list_printers(),
                        "config": printing.config(conn),
                    },
                )
            except Exception as error:  # noqa: BLE001
                self._json(500, {"error": str(error)})
            finally:
                conn.close()
            return
        match = re.fullmatch(r"/api/mp/transactions/([^/]+)/candidates", parsed.path)
        if match:
            conn = _conn()
            try:
                self._json(
                    200,
                    {
                        "items": mp_panel.candidates(conn, match.group(1)),
                        "context": mp_panel.payment_context(conn, match.group(1)),
                    },
                )
            except Exception as error:  # noqa: BLE001
                self._json(500, {"error": str(error)})
            finally:
                conn.close()
            return
        if self.path == "/health":
            self._json(200, {"ok": True})
            return
        self._json(404, {"error": "not found"})

    def _body(self) -> dict[str, Any]:
        size = int(self.headers.get("Content-Length") or 0)
        if not size:
            return {}
        try:
            return json.loads(self.rfile.read(size).decode("utf-8"))
        except json.JSONDecodeError:
            return {}

    def do_POST(self) -> None:  # noqa: N802
        conn = _conn()
        try:
            body = self._body()
            path = self.path

            if path == "/api/telemetry/consent":
                try:
                    permitido = body.get("consentimento")
                    if not isinstance(permitido, bool):
                        self._json(400, {
                            "ok": False,
                            "erro": "campo 'consentimento' deve ser true ou false",
                        })
                        return
                    resultado = telemetria.consentir(
                        conn,
                        permitido,
                        origem=str(body.get("origem") or "agente-instalacao"),
                    )
                    self._json(200, {"ok": True, **resultado})
                except Exception as error:  # noqa: BLE001
                    self._json(500, {
                        "ok": False,
                        "erro": f"{type(error).__name__}: {error}"[:400],
                    })
                return
            if path == "/api/telemetry/send":
                try:
                    resultado = telemetria.enviar(conn, force=True)
                    self._json(200 if resultado.get("ok") else 502, resultado)
                except Exception as error:  # noqa: BLE001
                    self._json(500, {
                        "ok": False,
                        "erro": f"{type(error).__name__}: {error}"[:400],
                    })
                return
            if path == "/api/agent/chat":
                try:
                    resultado = agent_chat.ask(
                        conn,
                        body.get("messages") or [],
                        context=body.get("context") or {},
                        state=app_data(conn),
                    )
                    self._json(200, resultado)
                except Exception as error:  # noqa: BLE001
                    self._json(500, {
                        "ok": False,
                        "erro": f"{type(error).__name__}: {error}"[:500],
                    })
                return
            if path == "/api/seed":
                self._json(200, seed_demo(conn))
                return
            if path == "/api/demo/reset":
                self._json(200, reset_demo(conn))
                return
            if path == "/api/demo/purge":
                self._json(200, purge_demo(conn))
                return
            if path == "/api/payment/policy":
                self._json(200, _set_policy(conn, body))
                return
            if path == "/api/payment/mp":
                self._json(200, _set_mp(conn, body))
                return
            if path == "/api/payment/pix-modal":
                self._json(200, _set_pix_modal(conn, body))
                return
            if path == "/api/geo/reverse":
                try:
                    lat = float(body.get("lat"))
                    lng = float(body.get("lng"))
                except (TypeError, ValueError):
                    raise ValueError("coordenadas inválidas")
                self._json(
                    200,
                    {"ok": True, "location": map_geocode.reverse(lat, lng)},
                )
                return
            if path == "/api/geo/geocode-missing":
                result = map_geocode.geocode_missing(
                    conn, int(body.get("limit") or 12)
                )
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/whatsapp/auto-reply":
                result = whatsapp_settings.set_auto_reply(
                    conn,
                    enabled=bool(body.get("enabled")),
                    mode=str(body.get("mode") or "heuristic"),
                )
                result["llm_ready"] = ai_settings.ready(conn)
                self._json(200, {"ok": True, "auto_reply": result})
                return
            if path == "/api/kitchen/config":
                kitchen_settings.set_tolerance_minutes(
                    conn, int(body.get("tolerance_minutes") or 25)
                )
                if body.get("delivery_tolerance_minutes") is not None:
                    kitchen_settings.set_delivery_tolerance_minutes(
                        conn, int(body.get("delivery_tolerance_minutes"))
                    )
                if body.get("delivery_estimate_minutes") is not None:
                    kitchen_settings.set_delivery_estimate_minutes(
                        conn, int(body.get("delivery_estimate_minutes"))
                    )
                if body.get("delivery_fee_cents") is not None:
                    kitchen_settings.set_delivery_fee_cents(
                        conn, int(body.get("delivery_fee_cents"))
                    )
                if body.get("request_reference") is not None:
                    kitchen_settings.set_request_reference(
                        conn, bool(body.get("request_reference"))
                    )
                if body.get("request_access") is not None:
                    kitchen_settings.set_request_access(
                        conn, bool(body.get("request_access"))
                    )
                self._json(
                    200,
                    {"ok": True, "kitchen": kitchen_settings.snapshot(conn)},
                )
                return
            if path == "/api/printers/config":
                self._json(
                    200,
                    {
                        "ok": True,
                        "printing": printing.set_config(
                            conn,
                            printer=body.get("printer"),
                            enabled=bool(body.get("enabled", True)),
                            copies=int(body.get("copies") or 1),
                            width=int(body.get("width") or 42),
                        ),
                    },
                )
                return
            if path == "/api/mp/sync":
                result = mp_panel.sync(
                    conn,
                    days=int(body.get("days") or 30),
                    notify_since=SERVER_STARTED_AT,
                )
                self._json(200, {"ok": True, "sync": result, "mp": mp_panel.stats(conn)})
                return
            match = re.fullmatch(r"/api/mp/transactions/([^/]+)/link", path)
            if match:
                order_id = str(body.get("order_id") or "").strip()
                if not order_id:
                    raise ValueError("escolha um pedido")
                order = mp_panel.link_transaction(conn, match.group(1), order_id)
                self._json(
                    200,
                    {
                        "ok": True,
                        "order_id": order["id"],
                        "order_number": order["number"],
                        "status": order["status"],
                        "payment_status": order["payment_status"],
                    },
                )
                return
            if path == "/api/mp/demo":
                created = mp_panel.seed_demo_transactions(conn)
                self._json(200, {"ok": True, "created": created, "mp": mp_panel.stats(conn)})
                return
            if path == "/api/mp/simulate":
                self._json(
                    200,
                    simulate_pix(
                        conn,
                        amount_cents=body.get("amount_cents"),
                        order_id=str(body.get("order_id") or "").strip() or None,
                    ),
                )
                return
            if path == "/api/expenses/manual":
                self._json(200, _create_expense(conn, body))
                return
            if path == "/api/expenses/import":
                self._json(200, _import_expenses(conn, body))
                return
            if path == "/api/menu/assistant":
                if not ai_settings.ready(conn):
                    raise AIError("ative o LLM em Ajustes para usar o assistente de cardápio")
                settings = ai_settings.get(conn)
                key = ai_settings.get_key(conn)
                catalog = [
                    {"category": category["name"], "items": [item["name"] for item in category["items"]]}
                    for category in _catalog(conn)
                ]
                result = ai_menu.extract(
                    settings,
                    key,
                    messages=body.get("messages") or [],
                    text=str(body.get("text") or ""),
                    catalog=catalog,
                    image_urls=body.get("image_urls") or [],
                )
                validated = menu_assistant.validate(conn, result["operations"])
                self._json(
                    200,
                    {
                        "ok": True,
                        "reply": result["reply"],
                        "operations": validated["operations"],
                        "missing": result["missing"] + validated["missing"],
                    },
                )
                return
            if path == "/api/menu/assistant/commit":
                result = menu_assistant.commit(conn, body.get("operations") or [])
                self._json(200, {"ok": True, "result": result, "catalog": _catalog(conn)})
                return
            if path == "/api/menu/upload":
                result = menu_assistant.save_image(
                    str(body.get("data") or ""),
                    str(body.get("filename") or "imagem"),
                )
                self._json(200, {"ok": True, **result})
                return
            match = re.fullmatch(r"/api/items/([^/]+)/active", path)
            if match:
                result = catalog_manage.set_item_active(
                    conn, match.group(1), bool(body.get("active"))
                )
                self._json(200, {"ok": True, **result, "catalog": _catalog(conn)})
                return
            if path == "/api/catalog/preview":
                payload = kicardapio.fetch_menu(str(body.get("url") or ""))
                self._json(200, {"ok": True, "preview": kicardapio.preview(payload)})
                return
            if path == "/api/catalog/import":
                payload = kicardapio.fetch_menu(str(body.get("url") or ""))
                result = kicardapio.import_menu(conn, payload, str(body.get("mode") or "merge"))
                self._json(200, {"ok": True, "result": result, "catalog": _catalog(conn)})
                return
            if path == "/api/whatsapp/ingest":
                with transaction(conn):
                    result = whatsapp_inbound.ingest(conn, body)
                whatsapp_supervisor.scan_async(DB_PATH)
                moved = None
                if result.get("thread"):
                    texts = [
                        str(message.get("body") or "")
                        for message in body.get("messages", [])
                        if message.get("direction") != "out"
                    ]
                    outbound = [
                        str(message.get("body") or "")
                        for message in body.get("messages", [])
                        if message.get("direction") == "out"
                    ]
                    if result.get("stored"):
                        try:
                            orders_ai.auto_create(conn, result["thread"]["id"], texts)
                        except Exception:  # noqa: BLE001
                            pass
                    moved = order_payment_intent.apply(
                        conn, result["thread"]["id"], texts, outbound
                    )
                self._json(200, {"ok": True, **result, "payment_intent": moved})
                return
            if path == "/api/whatsapp/reprocess":
                thread_id = str(body.get("thread_id") or "").strip()
                if not whatsapp_settings.enabled(conn):
                    raise ComposerError("resposta automática desligada")
                row = conn.execute(
                    """SELECT id, body FROM whatsapp_messages
                       WHERE thread_id = ? AND direction = 'in'
                       ORDER BY COALESCE(sent_at, created_at) DESC, created_at DESC
                       LIMIT 1""",
                    (thread_id,),
                ).fetchone()
                if row is None:
                    raise ValueError("nenhuma mensagem do cliente nesta conversa")
                result = whatsapp_auto_reply._process(
                    conn, thread_id, row["id"], row["body"]
                )
                self._json(200, {"ok": True, "result": result})
                return
            if path == "/api/whatsapp/kind":
                thread_id = str(body.get("thread_id") or "").strip()
                kind = str(body.get("kind") or "unknown").strip()
                row = conn.execute(
                    "SELECT customer_id FROM whatsapp_threads WHERE id = ?", (thread_id,)
                ).fetchone()
                if row is None:
                    raise ValueError("conversa não encontrada")
                with transaction(conn):
                    kind = whatsapp_contacts.set_kind(conn, row["customer_id"], kind)
                self._json(200, {"ok": True, "kind": kind})
                return
            if path == "/api/whatsapp/suggest":
                if not ai_settings.ready(conn):
                    raise ComposerError("ative a triagem com LLM em Ajustes para sugerir respostas")
                thread_id = str(body.get("thread_id") or "").strip()
                customer = conn.execute(
                    """SELECT c.id, c.name FROM whatsapp_threads t
                       JOIN customers c ON c.id = t.customer_id
                       WHERE t.id = ?""",
                    (thread_id,),
                ).fetchone()
                if customer is None:
                    raise ValueError("conversa não encontrada")
                kind = str(body.get("kind") or "").strip()
                if kind not in whatsapp_contacts.KINDS:
                    kind = whatsapp_contacts.get_kind(conn, customer["id"])
                if kind != "customer":
                    raise ComposerError("esta conversa não é de cliente; sugestões desativadas")
                rows = conn.execute(
                    """SELECT direction, body FROM whatsapp_messages
                       WHERE thread_id = ?
                       ORDER BY COALESCE(sent_at, created_at) DESC, created_at DESC
                       LIMIT 12""",
                    (thread_id,),
                ).fetchall()
                settings = ai_settings.get(conn)
                key = ai_settings.get_key(conn)
                payment = snapshot(conn)
                last_text = next(
                    (
                        str(row["body"] or "")
                        for row in rows
                        if row["direction"] == "in"
                    ),
                    "",
                )
                result = ai_deepseek.suggest_reply(
                    settings,
                    key,
                    contact_name=customer["name"],
                    messages=[dict(row) for row in reversed(rows)],
                    menu=_menu_context(conn),
                    payment_mode=payment["mode"],
                    pix_key=payment["pix_key"],
                    order=_order_context(conn, customer["id"]),
                    request_reference=kitchen_settings.get_request_reference(conn),
                    request_access=kitchen_settings.get_request_access(conn),
                    customer_context=whatsapp_auto_reply._customer_context(
                        conn, customer["id"]
                    ),
                    restriction=whatsapp_auto_reply._restriction(last_text),
                    for_children="crianca"
                    in whatsapp_auto_reply._normalize(last_text),
                    asking_price=whatsapp_auto_reply._asking_price(last_text),
                )
                items = _resolve_items(conn, result.get("items") or [])
                self._json(
                    200,
                    {
                        "ok": True,
                        "suggestion": result["body"],
                        "items": items,
                        "should_reply": result.get("should_reply", True),
                        "reason": result.get("reason", ""),
                        "contact_kind": result.get("contact_kind", ""),
                        "model": result["model"],
                    },
                )
                return
            if path == "/api/whatsapp/fill":
                thread_id = str(body.get("thread_id") or "").strip()
                text = str(body.get("body") or "").strip()
                if not text:
                    raise ComposerError("mensagem vazia")
                customer = conn.execute(
                    """SELECT c.name, c.phone_e164 FROM whatsapp_threads t
                       JOIN customers c ON c.id = t.customer_id
                       WHERE t.id = ?""",
                    (thread_id,),
                ).fetchone()
                if customer is None:
                    raise ValueError("conversa não encontrada")
                result = whatsapp_composer.fill(
                    text,
                    phone=customer["phone_e164"],
                    expected_name=customer["name"],
                )
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/whatsapp/open":
                thread_id = str(body.get("thread_id") or "").strip()
                customer = conn.execute(
                    """SELECT c.name, c.phone_e164 FROM whatsapp_threads t
                       JOIN customers c ON c.id = t.customer_id
                       WHERE t.id = ?""",
                    (thread_id,),
                ).fetchone()
                if customer is None:
                    raise ValueError("conversa não encontrada")
                result = whatsapp_composer.open_chat(
                    phone=customer["phone_e164"],
                    expected_name=customer["name"],
                )
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/whatsapp/paste":
                thread_id = str(body.get("thread_id") or "").strip()
                customer = conn.execute(
                    """SELECT c.name, c.phone_e164 FROM whatsapp_threads t
                       JOIN customers c ON c.id = t.customer_id
                       WHERE t.id = ?""",
                    (thread_id,),
                ).fetchone()
                if customer is None:
                    raise ValueError("conversa não encontrada")
                result = whatsapp_composer.paste(
                    phone=customer["phone_e164"],
                    expected_name=customer["name"],
                )
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/whatsapp/menu-card":
                item_ids = [str(item) for item in (body.get("item_ids") or []) if str(item).strip()]
                card = whatsapp_menu_card.generate(conn, item_ids)
                self._json(200, {"ok": True, **card})
                return
            if path == "/api/whatsapp/menu-card/paste":
                thread_id = str(body.get("thread_id") or "").strip()
                item_ids = [str(item) for item in (body.get("item_ids") or []) if str(item).strip()]
                customer = conn.execute(
                    """SELECT c.name, c.phone_e164 FROM whatsapp_threads t
                       JOIN customers c ON c.id = t.customer_id
                       WHERE t.id = ?""",
                    (thread_id,),
                ).fetchone()
                if customer is None:
                    raise ValueError("conversa não encontrada")
                card = whatsapp_menu_card.generate(conn, item_ids)
                result = whatsapp_composer.paste_image(
                    card["path"],
                    phone=customer["phone_e164"],
                    expected_name=customer["name"],
                )
                self._json(200, {"ok": True, "image": card, **result})
                return
            if path == "/api/whatsapp/order/detect":
                thread_id = str(body.get("thread_id") or "").strip()
                result = orders_ai.detect(conn, thread_id)
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/whatsapp/order/commit":
                thread_id = str(body.get("thread_id") or "").strip()
                result = orders_ai.commit(conn, thread_id, body)
                self._json(200, {"ok": True, **result})
                return
            if path == "/api/ai/settings":
                ai_settings.update(
                    conn,
                    enabled=bool(body.get("enabled")),
                    model=body.get("model"),
                    base_url=body.get("base_url"),
                    api_key=(str(body.get("api_key") or "").strip() or None),
                )
                self._json(200, {"ok": True, "ai": ai_settings.snapshot(conn)})
                return
            if path == "/api/ai/clear":
                ai_settings.clear_key(conn)
                self._json(200, {"ok": True, "ai": ai_settings.snapshot(conn)})
                return
            if path == "/api/ai/test":
                settings = ai_settings.get(conn)
                key = ai_settings.get_key(conn)
                result = ai_deepseek.test_connection(settings, key)
                self._json(200, {"ok": True, "result": result})
                return
            if path == "/api/ai/retry":
                conn.execute(
                    "UPDATE whatsapp_messages SET llm_status = 'pending' WHERE llm_status = 'error'"
                )
                self._json(200, {"ok": True})
                return
            if path == "/api/expense-categories":
                expenses.create_category(conn, str(body.get("name") or ""))
                self._json(200, {"ok": True, **expenses.stats(conn, **_expense_filters(body))})
                return
            if path == "/api/expense-categories/delete":
                expenses.delete_category(conn, str(body.get("id") or ""))
                self._json(200, {"ok": True, **expenses.stats(conn, **_expense_filters(body))})
                return
            if path == "/api/expense-rules":
                expenses.save_rule(
                    conn,
                    pattern=str(body.get("pattern") or ""),
                    category_id=str(body.get("category_id") or ""),
                    vendor_id=body.get("vendor_id") or None,
                )
                self._json(200, {"ok": True, **expenses.stats(conn, **_expense_filters(body))})
                return
            if path == "/api/expense-rules/delete":
                expenses.delete_rule(conn, str(body.get("id") or ""))
                self._json(200, {"ok": True, **expenses.stats(conn, **_expense_filters(body))})
                return
            if path == "/api/shutdown":
                self._json(200, {"ok": True})
                try:
                    whatsapp_bidi.shutdown()
                except Exception:  # noqa: BLE001
                    pass
                threading.Thread(
                    target=self.server.shutdown, daemon=True
                ).start()
                return
            if path == "/api/notifications/read":
                if body.get("all"):
                    mark_all_read(conn)
                elif body.get("id"):
                    mark_read(conn, str(body["id"]))
                self._json(200, {"ok": True, "unread": unread_count(conn)})
                return
            if path == "/api/notifications/delete":
                removed = 0
                if body.get("all"):
                    removed = clear_alerts(conn, only_read=bool(body.get("only_read")))
                elif body.get("id"):
                    removed = 1 if remove_alert(conn, str(body["id"])) else 0
                self._json(
                    200,
                    {
                        "ok": True,
                        "removed": removed,
                        "unread": unread_count(conn),
                        "items": list_alerts(conn, limit=30),
                    },
                )
                return

            if path == "/api/informativos/sync":
                try:
                    resultado = informativos.sync(conn, force=True)
                    self._json(
                        200,
                        {
                            **resultado,
                            "unread": unread_count(conn),
                            "items": list_alerts(conn, limit=30),
                        },
                    )
                except Exception as error:  # noqa: BLE001
                    self._json(500, {"ok": False, "erro": f"{type(error).__name__}: {error}"[:400]})
                return

            match = re.fullmatch(r"/api/orders/([^/]+)/(transition|confirm|charge|adjust|cancel|refund|settle|print|address|correct)", path)
            if match:
                order_id, action = match.groups()
                if action == "transition":
                    self._json(200, _transition(conn, order_id, str(body.get("to") or "")))
                elif action == "confirm":
                    self._json(200, _confirm(conn, order_id, body))
                elif action == "adjust":
                    self._json(200, _adjust(conn, order_id, body))
                elif action == "cancel":
                    result = order_refunds.cancel_order(
                        conn,
                        order_id,
                        reason=str(body.get("reason") or ""),
                        notify=bool(body.get("notify", True)),
                    )
                    self._json(200, {"ok": True, **result})
                elif action == "refund":
                    result = order_refunds.refund_order(
                        conn,
                        order_id,
                        reason=str(body.get("reason") or ""),
                        notify=bool(body.get("notify", True)),
                    )
                    self._json(200, {"ok": True, **result})
                elif action == "settle":
                    result = order_delivery.settle(conn, order_id)
                    self._json(200, {"ok": True, "order": result})
                elif action == "print":
                    self._json(200, {"ok": True, "job": printing.reprint(conn, order_id)})
                elif action == "correct":
                    result = order_correction.correct_order(
                        conn,
                        order_id,
                        notify=bool(body.get("notify", True)),
                        force=bool(body.get("force", False)),
                    )
                    self._json(200, {"ok": True, **result})
                elif action == "address":
                    payload = dict(body)
                    geocoded = False
                    if payload.get("lat") in (None, "") or payload.get("lng") in (None, ""):
                        found = map_geocode.forward(payload)
                        if found:
                            payload["lat"] = found["lat"]
                            payload["lng"] = found["lng"]
                            geocoded = True
                            for field in (
                                "street",
                                "number",
                                "district",
                                "city",
                                "state",
                                "postal_code",
                            ):
                                if not payload.get(field) and found.get(field):
                                    payload[field] = found[field]
                    address = order_address.set_address(conn, order_id, payload)
                    self._json(
                        200, {"ok": True, "address": address, "geocoded": geocoded}
                    )
                else:
                    self._json(200, _charge(conn, order_id))
                return

            match = re.fullmatch(r"/api/expenses/([^/]+)/classify", path)
            if match:
                self._json(200, _classify_expense(conn, match.group(1), body))
                return

            match = re.fullmatch(r"/api/charges/([^/]+)/refresh", path)
            if match:
                self._json(200, _refresh_charge(conn, match.group(1)))
                return

            match = re.fullmatch(r"/api/outbox/([^/]+)/(prepare|sent|cancel)", path)
            if match:
                item_id, action = match.groups()
                if action == "prepare":
                    self._json(200, _prepare(conn, item_id))
                elif action == "sent":
                    self._json(200, _sent(conn, item_id))
                else:
                    self._json(200, _cancel_message(conn, item_id, body))
                return

            self._json(404, {"error": "not found"})
        except DemoError as error:
            self._json(409, {"error": str(error)})
        except (PaymentPolicyError, OrderTransitionError, ValueError, outbox.OutboxError, MercadoPagoError, ExpenseError, CatalogImportError, AIError, ComposerError, OrderAIError, MenuCardError, RefundError, MenuAssistantError, DeliveryPaymentError) as error:
            self._json(400, {"error": str(error)})
        except Exception as error:  # noqa: BLE001
            self._json(500, {"error": f"{type(error).__name__}: {error}"})
        finally:
            conn.close()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


def main() -> int:
    parser = argparse.ArgumentParser(description="console local do anota.aqui")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--purge-demo", action="store_true", help="remove dados de demonstração")
    args = parser.parse_args()

    global DB_PATH
    if args.db is not None:
        DB_PATH = args.db
    ensure_parent(DB_PATH)
    conn = _conn()
    if args.purge_demo:
        print(json.dumps(purge_demo(conn), ensure_ascii=False))
        conn.close()
        return 0
    conn.close()

    if os.environ.get("ANOTA_MP", "1") != "0":
        threading.Thread(target=_mp_poll_loop, daemon=True).start()
    threading.Thread(target=_geocode_loop, daemon=True).start()
    threading.Thread(target=_correction_loop, daemon=True).start()
    if os.environ.get("ANOTA_INFORMATIVOS", "1") != "0":
        threading.Thread(target=_informativos_loop, daemon=True).start()
    if os.environ.get("ANOTA_PRINT", "1") != "0":
        threading.Thread(target=printing.worker_loop, daemon=True).start()
    if os.environ.get("ANOTA_AUTO_UPDATE", "1") != "0":
        threading.Thread(
            target=whatsapp_auto_reply.update_loop,
            args=(DB_PATH,),
            daemon=True,
        ).start()
        threading.Thread(
            target=whatsapp_auto_reply.supervise_loop,
            args=(DB_PATH,),
            daemon=True,
        ).start()
    threading.Thread(
        target=whatsapp_supervisor.run_forever, args=(DB_PATH,), daemon=True
    ).start()
    if os.environ.get("ANOTA_BIDI", "1") != "0":
        threading.Thread(target=whatsapp_bidi.run_forever, args=(DB_PATH,), daemon=True).start()
    if os.environ.get("ANOTA_AI", "1") != "0":
        threading.Thread(target=ai_worker.run_forever, args=(DB_PATH,), daemon=True).start()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f"http://{args.host}:{args.port}"
    print(f"anota.aqui console em {url}")
    print(f"banco: {DB_PATH}")
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        whatsapp_bidi.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
