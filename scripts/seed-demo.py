#!/usr/bin/env python3
"""Popula o banco com uma jornada simulada completa do anota.aqui.

Mantém configurações, chaves, OAuth, cardápio, estações e impressoras.
Limpa somente os dados transacionais (pedidos, clientes, mensagens, pagamentos,
endereços, avisos, caixa de saída e despesas).

Uso:
    python scripts/seed-demo.py
    python scripts/seed-demo.py --db caminho/anota.sqlite
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from anota_core import alerts
from anota_core.db import migrate, open_db
from anota_core.ids import uuid7
from anota_core.orders import address as order_address
from anota_core.orders import delivery
from anota_core.orders.repo import (
    confirm_payment,
    create_order,
    get_order,
    transition_order,
)
from anota_core.outbox import repo as outbox
from anota_core.outbox.repo import ensure_customer
from anota_core.whatsapp import contacts

CLEAR_TABLES = (
    "agent_runs",
    "tool_calls",
    "change_log",
    "print_jobs",
    "outbox_events",
    "outbox_items",
    "payment_events",
    "payment_charges",
    "payments",
    "order_item_modifiers",
    "order_items",
    "order_events",
    "orders",
    "item_tags",
    "item_modifier_groups",
    "availability",
    "items",
    "categories",
    "auto_reply_log",
    "whatsapp_messages",
    "whatsapp_threads",
    "customer_payment_methods",
    "notifications",
    "expenses",
    "addresses",
    "customers",
    "mp_transactions",
)

MENU = {
    "frango": ("Frango Grelhado", 2200),
    "milanesa": ("Frango à Milanesa", 2400),
    "parmegiana": ("Frango à Parmegiana", 2700),
    "figado": ("Isca de Fígado Acebolado", 2400),
    "suina": ("Carne suína ensopada c/ batata e abóbora", 2990),
    "arroz": ("Extra de arroz", 600),
    "feijao": ("Extra de feijão", 600),
    "legumes": ("Extra de legumes", 500),
    "coca_lata": ("Coca-Cola Lata", 690),
    "coca_2l": ("Coca-Cola 2L", 1790),
    "fanta_lata": ("Fanta Laranja Lata", 600),
    "agua": ("Água sem gás 500ml", 300),
}


def _now() -> int:
    return int(time.time() * 1000)


def _ago(minutes: float) -> int:
    return _now() - int(minutes * 60_000)


def _item(key: str, qty: int = 1) -> dict:
    name, price = MENU[key]
    return {"name": name, "unit_price_cents": price, "qty": qty}


def _clear(conn: sqlite3.Connection) -> None:
    existing = {
        row["name"]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    conn.execute("PRAGMA foreign_keys = OFF")
    for table in CLEAR_TABLES:
        if table in existing:
            conn.execute(f"DELETE FROM {table}")
    conn.execute("PRAGMA foreign_keys = ON")
    problems = list(conn.execute("PRAGMA foreign_key_check"))
    if problems:
        raise RuntimeError(f"chaves estrangeiras inconsistentes: {problems[:3]}")


def _thread(conn: sqlite3.Connection, customer: dict, last_at: int) -> str:
    thread_id = uuid7(last_at)
    conn.execute(
        """INSERT INTO whatsapp_threads
           (id, customer_id, phone_e164, last_inbound_at, last_outbound_at,
            last_seen_at, created_at, updated_at)
           VALUES (?, ?, ?, NULL, NULL, ?, ?, ?)""",
        (thread_id, customer["id"], customer["phone_e164"], last_at, last_at, last_at),
    )
    return thread_id


def _message(
    conn: sqlite3.Connection,
    thread_id: str,
    customer: dict,
    direction: str,
    body: str,
    kind: str,
    at: int,
) -> None:
    conn.execute(
        """INSERT INTO whatsapp_messages
           (id, thread_id, customer_id, direction, author, body, kind, sentiment,
            summary, needs_attention, confidence, source, sent_at, created_at,
            classifier, llm_status)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'neutral', ?, 0, 0.92, 'whatsapp-web',
                   ?, ?, 'rules', 'none')""",
        (
            uuid7(at),
            thread_id,
            customer["id"],
            direction,
            "atendente" if direction == "out" else customer["name"],
            body,
            kind,
            body[:120],
            at,
            at,
        ),
    )
    column = "last_inbound_at" if direction == "in" else "last_outbound_at"
    conn.execute(
        f"""UPDATE whatsapp_threads
            SET {column} = MAX(COALESCE({column}, 0), ?),
                last_seen_at = MAX(COALESCE(last_seen_at, 0), ?),
                updated_at = ?
            WHERE id = ?""",
        (at, at, at, thread_id),
    )


def _order(
    conn: sqlite3.Connection,
    customer: dict,
    items: list[dict],
    *,
    payment: str,
    flow: tuple[str, ...],
    created_min: float,
    updated_min: float,
    address: dict,
    notes: str | None = None,
    canceled: bool = False,
) -> dict:
    created = _ago(created_min)
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=items,
        delivery_fee_cents=500,
        notes=notes,
        created_by="demo",
        eta_minutes=45,
    )
    order_id = order["id"]
    method = "cash" if payment == "cash" else "pix_static"
    conn.execute(
        """UPDATE orders SET fulfillment = 'delivery', payment_method = ?,
                  created_at = ?, updated_at = ?
           WHERE id = ?""",
        (method, created, created, order_id),
    )

    if canceled:
        transition_order(conn, order_id, "canceled", actor="human", actor_ref="demo")
        return order

    transition_order(conn, order_id, "quoted", actor="human", actor_ref="demo")
    transition_order(
        conn, order_id, "awaiting_payment", actor="human", actor_ref="demo"
    )
    order_address.set_address(conn, order_id, address, actor_ref="demo")

    if payment == "pix":
        current = get_order(conn, order_id) or order
        confirm_payment(
            conn,
            order_id,
            amount_cents=int(current["total_cents"]),
            method="pix_static",
            actor="human",
            actor_ref="demo",
            source="admin_declaration",
            payload_hash="demo",
        )

    for target in flow:
        transition_order(conn, order_id, target, actor="human", actor_ref="demo")

    if payment == "cash" and "delivered" in flow:
        delivery.settle(conn, order_id, actor_ref="demo")

    # timestamps dos eventos: criado -> última etapa
    events = conn.execute(
        "SELECT id FROM order_events WHERE order_id = ? ORDER BY ts, id",
        (order_id,),
    ).fetchall()
    updated = _ago(updated_min)
    if events:
        step = (updated - created) / max(1, len(events) - 1)
        for index, event in enumerate(events):
            ts = int(created + step * index)
            conn.execute(
                "UPDATE order_events SET ts = ? WHERE id = ?", (ts, event["id"])
            )
    conn.execute(
        "UPDATE orders SET created_at = ?, updated_at = ? WHERE id = ?",
        (created, updated, order_id),
    )
    conn.execute(
        """UPDATE payments SET created_at = ?, confirmed_at = ?
           WHERE order_id = ? AND status = 'confirmed'""",
        (created, updated, order_id),
    )
    return order


def _seed_catalog(conn: sqlite3.Connection) -> None:
    now = _now()
    station_ids: dict[str, str] = {}
    for slug, name, kind in (
        ("cozinha", "Cozinha", "kitchen"),
        ("bar", "Bar", "bar"),
    ):
        row = conn.execute(
            "SELECT id FROM stations WHERE slug = ?", (slug,)
        ).fetchone()
        if row is not None:
            station_ids[slug] = row["id"]
            continue
        station_id = f"demo_st_{slug}"
        conn.execute(
            """INSERT OR IGNORE INTO stations
               (id, name, slug, kind, active, sort, created_at, updated_at)
               VALUES (?, ?, ?, ?, 1, 0, ?, ?)""",
            (station_id, name, slug, kind, now, now),
        )
        station_ids[slug] = station_id
    categories = (
        ("demo_cat_principais", "Pratos", "pratos", 0),
        ("demo_cat_extras", "Extras", "extras", 1),
        ("demo_cat_bebidas", "Bebidas", "bebidas", 2),
    )
    for category_id, name, slug, sort in categories:
        conn.execute(
            """INSERT OR IGNORE INTO categories
               (id, name, slug, sort, active, created_at, updated_at)
               VALUES (?, ?, ?, ?, 1, ?, ?)""",
            (category_id, name, slug, sort, now, now),
        )
    catalog = (
        ("frango", "demo_cat_principais", "Frango Grelhado", "Marmita montável com frango grelhado, arroz, feijão e salada.", 2200, "cozinha", 0),
        ("milanesa", "demo_cat_principais", "Frango à Milanesa", "Frango à milanesa com arroz, feijão e salada.", 2400, "cozinha", 1),
        ("parmegiana", "demo_cat_principais", "Frango à Parmegiana", "Frango à parmegiana com molho de tomate e queijo gratinado.", 2700, "cozinha", 2),
        ("figado", "demo_cat_principais", "Isca de Fígado Acebolado", "Isca de fígado acebolado com arroz, feijão e legumes.", 2400, "cozinha", 3),
        ("suina", "demo_cat_principais", "Carne suína ensopada c/ batata e abóbora", "Carne suína ensopada com batata, abóbora, arroz, feijão e purê.", 2990, "cozinha", 4),
        ("arroz", "demo_cat_extras", "Extra de arroz", "Porção extra de arroz.", 600, "cozinha", 5),
        ("feijao", "demo_cat_extras", "Extra de feijão", "Porção extra de feijão.", 600, "cozinha", 6),
        ("legumes", "demo_cat_extras", "Extra de legumes", "Porção extra de legumes.", 500, "cozinha", 7),
        ("coca_lata", "demo_cat_bebidas", "Coca-Cola Lata", "Refrigerante Coca-Cola em lata.", 690, "bar", 8),
        ("coca_2l", "demo_cat_bebidas", "Coca-Cola 2L", "Refrigerante Coca-Cola 2 litros.", 1790, "bar", 9),
        ("fanta_lata", "demo_cat_bebidas", "Fanta Laranja Lata", "Refrigerante Fanta Laranja em lata.", 600, "bar", 10),
        ("agua", "demo_cat_bebidas", "Água sem gás 500ml", "Água mineral sem gás 500 ml.", 300, "bar", 11),
    )
    for key, category_id, name, description, price, station, sort in catalog:
        conn.execute(
            """INSERT OR IGNORE INTO items
               (id, category_id, name, description, price_cents, station_id,
                active, sort, image_url, source, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, 1, ?, NULL, 'demo', ?, ?)""",
            (
                f"demo_item_{key}",
                category_id,
                name,
                description,
                price,
                station_ids[station],
                sort,
                now,
                now,
            ),
        )
    conn.execute(
        """INSERT INTO settings (key, value, updated_at)
           VALUES ('store.name', 'Cantina do Bairro', ?)
           ON CONFLICT(key) DO UPDATE SET
             value = excluded.value, updated_at = excluded.updated_at""",
        (now,),
    )


def seed(conn: sqlite3.Connection) -> dict:
    _clear(conn)
    _seed_catalog(conn)

    people = {
        "marina": ensure_customer(conn, "+55 21 99876-5432", "Marina Alves"),
        "joao": ensure_customer(conn, "+55 21 99765-4321", "João Pereira"),
        "ana": ensure_customer(conn, "+55 21 99654-3210", "Ana Costa"),
        "carlos": ensure_customer(conn, "+55 21 99543-2109", "Carlos Lima"),
    }
    for customer in people.values():
        contacts.set_kind(conn, customer["id"], "customer")

    addresses = {
        "marina": {
            "street": "Rua das Palmeiras",
            "number": "245",
            "complement": "Apto 302, Bloco B",
            "district": "Botafogo",
            "city": "Rio de Janeiro",
            "state": "RJ",
            "reference": "Portaria azul, ao lado da padaria",
            "access_notes": "3º andar, elevador",
            "lat": -22.9519,
            "lng": -43.1840,
        },
        "joao": {
            "street": "Rua Voluntários da Pátria",
            "number": "180",
            "complement": "Casa 2",
            "district": "Botafogo",
            "city": "Rio de Janeiro",
            "state": "RJ",
            "reference": "Em frente ao mercado",
            "access_notes": "Casa, portão preto",
            "lat": -22.9536,
            "lng": -43.1892,
        },
        "ana": {
            "street": "Av. Nossa Senhora de Copacabana",
            "number": "1500",
            "complement": "Apto 801",
            "district": "Copacabana",
            "city": "Rio de Janeiro",
            "state": "RJ",
            "reference": "Prédio com toldo verde",
            "access_notes": "8º andar, elevador",
            "lat": -22.9711,
            "lng": -43.1870,
        },
        "carlos": {
            "street": "Rua da Assembleia",
            "number": "50",
            "complement": "Sala 1204",
            "district": "Centro",
            "city": "Rio de Janeiro",
            "state": "RJ",
            "reference": "Ao lado da estação",
            "access_notes": "12º andar, elevador",
            "lat": -22.9035,
            "lng": -43.1765,
        },
    }

    orders = {}
    orders["joao_new"] = _order(
        conn,
        people["joao"],
        [_item("suina", 2)],
        payment="cash",
        flow=(),
        created_min=120,
        updated_min=8,
        address=addresses["joao"],
        notes="Sem cebola",
    )
    orders["marina"] = _order(
        conn,
        people["marina"],
        [_item("frango"), _item("coca_lata")],
        payment="pix",
        flow=("dispatched", "in_production"),
        created_min=66,
        updated_min=25,
        address=addresses["marina"],
        notes="Frango bem passado",
    )
    orders["ana_ready"] = _order(
        conn,
        people["ana"],
        [_item("parmegiana"), _item("fanta_lata")],
        payment="cash",
        flow=("in_production", "ready"),
        created_min=58,
        updated_min=9,
        address=addresses["ana"],
    )
    orders["carlos_route"] = _order(
        conn,
        people["carlos"],
        [_item("suina"), _item("agua")],
        payment="pix",
        flow=("dispatched", "in_production", "ready", "out_for_delivery"),
        created_min=82,
        updated_min=18,
        address=addresses["carlos"],
    )
    orders["marina_delivered"] = _order(
        conn,
        people["marina"],
        [_item("milanesa"), _item("agua")],
        payment="cash",
        flow=("in_production", "ready", "out_for_delivery", "delivered"),
        created_min=150,
        updated_min=62,
        address=addresses["marina"],
    )
    orders["ana_pix"] = _order(
        conn,
        people["ana"],
        [_item("figado"), _item("fanta_lata")],
        payment="none",
        flow=(),
        created_min=6,
        updated_min=4,
        address=addresses["ana"],
    )
    orders["joao_canceled"] = _order(
        conn,
        people["joao"],
        [_item("frango")],
        payment="none",
        flow=(),
        created_min=180,
        updated_min=120,
        address=addresses["joao"],
        notes="Cliente desistiu",
        canceled=True,
    )

    numbers = {
        "joao_new": 1042,
        "marina": 1043,
        "ana_ready": 1044,
        "carlos_route": 1045,
        "marina_delivered": 1046,
        "ana_pix": 1047,
        "joao_canceled": 1048,
    }
    for key, number in numbers.items():
        conn.execute(
            "UPDATE orders SET number = ? WHERE id = ?",
            (number, orders[key]["id"]),
        )

    # Conversa principal: atendimento, pedido, Pix, endereço e pós-venda.
    marina_thread = _thread(conn, people["marina"], _ago(29))
    marina_messages = [
        ("in", "Boa noite! Vocês estão abertos?", "greeting", 72),
        ("out", "Boa noite, Marina! Estamos sim. Quer ver o cardápio ou já sabe o que vai pedir?", "greeting", 71),
        ("in", "Quero ver o cardápio", "order", 69),
        (
            "out",
            "Hoje temos: Frango Grelhado R$ 22,00; Frango à Milanesa R$ 24,00; "
            "Parmegiana R$ 27,00; Carne suína R$ 29,90. Bebidas: Coca lata R$ 6,90, "
            "Fanta lata R$ 6,00 e água R$ 3,00. O que você quer pedir?",
            "order",
            68,
        ),
        ("in", "Quero 1 frango grelhado e 1 coca lata", "order", 66),
        (
            "out",
            "Anotei: 1 Frango Grelhado + 1 Coca-Cola Lata. Subtotal R$ 28,90 + "
            "taxa de entrega R$ 5,00 = R$ 33,90. Como prefere pagar: Pix ou ao entregador?",
            "order",
            65,
        ),
        ("in", "Pix", "payment", 63),
        (
            "out",
            "Perfeito. Chave Pix 21973653325. A confirmação é automática; "
            "assim que cair, eu te aviso.",
            "payment",
            62,
        ),
        ("in", "Fiz o Pix", "payment", 60),
        (
            "out",
            "Confirmação recebida! Seu pedido já está com a cozinha. "
            "Me passa o endereço completo, por favor.",
            "order",
            58,
        ),
        (
            "in",
            "Rua das Palmeiras, 245, Apto 302, Bloco B, Botafogo. "
            "Referência: portaria azul, ao lado da padaria. É para subir: 3º andar, elevador.",
            "order",
            56,
        ),
        (
            "out",
            "Endereço anotado. Seu pedido sai em cerca de 40 minutos. Obrigada!",
            "order",
            55,
        ),
        ("in", "Chegou, obrigada!", "other", 30),
        ("out", "Que bom! Bom apetite.", "other", 29),
    ]
    for direction, body, kind, minutes in marina_messages:
        _message(conn, marina_thread, people["marina"], direction, body, kind, _ago(minutes))

    joao_thread = _thread(conn, people["joao"], _ago(110))
    joao_messages = [
        ("in", "Boa tarde, tem carne suína ensopada?", "order", 120),
        ("out", "Tem sim! R$ 29,90. Quer que eu anote?", "order", 119),
        ("in", "Quero 2", "order", 117),
        (
            "out",
            "Anotei 2 carne suína. Total R$ 64,80 com a taxa de entrega. "
            "Pix ou ao entregador?",
            "order",
            116,
        ),
        ("in", "Entregador", "payment", 114),
        ("out", "Combinado. Me passa o endereço completo?", "order", 113),
        (
            "in",
            "Rua Voluntários da Pátria, 180, Casa 2, Botafogo. Referência: em frente ao mercado.",
            "order",
            111,
        ),
        ("out", "Anotado. Seu pedido já está com a cozinha.", "order", 110),
    ]
    for direction, body, kind, minutes in joao_messages:
        _message(conn, joao_thread, people["joao"], direction, body, kind, _ago(minutes))

    # Avisos do operador
    alerts.add(
        conn,
        kind="mp_pix",
        ref="demo:pix:1043",
        title="Pix recebido",
        body="R$ 33,90 · Pedido #1043",
        payload={
            "amount_cents": 3390,
            "order_number": 1043,
            "order_id": orders["marina"]["id"],
            "description": "Marina Alves · Pix",
        },
    )
    alerts.add(
        conn,
        kind="system",
        ref="demo:new:1047",
        title="Novo pedido #1047",
        body="Ana Costa · aguardando Pix",
        payload={"order_number": 1047, "order_id": orders["ana_pix"]["id"]},
    )

    # Caixa de saída com avisos já enviados (histórico)
    for key, theme, body, event_key in (
        ("marina", "producao", "Pagamento confirmado. Seu pedido já está com a cozinha.", "paid"),
        ("carlos_route", "entrega", "Seu pedido saiu para entrega.", "out_for_delivery"),
        ("marina_delivered", "posvenda", "Pedido entregue. Como foi a experiência?", "delivered"),
    ):
        order = orders[key]
        try:
            item = outbox.enqueue(
                conn,
                theme=theme,
                customer_id=order["customer_id"],
                order_id=order["id"],
                body=body,
                event_key=event_key,
                priority=10,
                actor="system",
            )
            conn.execute(
                """UPDATE outbox_items
                   SET status = 'sent', sent_at = ?, inserted_at = ?,
                       sent_evidence = 'observed'
                   WHERE id = ?""",
                (_ago(10), _ago(10), item["id"]),
            )
        except Exception:
            pass

    return {
        "customers": len(people),
        "orders": len(orders),
        "messages": len(marina_messages) + len(joao_messages),
        "numbers": sorted(numbers.values()),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--db",
        default=os.path.join(
            os.environ.get("LOCALAPPDATA", ""), "anota.aqui", "anota.sqlite"
        ),
    )
    args = parser.parse_args()
    path = Path(args.db)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = open_db(path)
    try:
        migrate(conn)
        summary = seed(conn)
    finally:
        conn.close()
    print("dados simulados criados:")
    for key, value in summary.items():
        print(f"  {key}: {value}")
    print(f"banco: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
