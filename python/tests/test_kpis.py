import time

from anota_core.analytics import kpis
from anota_core.db import make_test_db
from anota_core.ids import uuid7
from anota_core.kitchen import settings as kitchen
from anota_core.orders import timing
from anota_core.orders.repo import create_order
from anota_core.outbox.repo import ensure_customer


def setup():
    conn = make_test_db()
    now = int(time.time() * 1000)
    base = now - 2 * 3_600_000
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    conn.execute(
        """INSERT INTO whatsapp_threads
           (id, customer_id, phone_e164, last_seen_at, created_at, updated_at)
           VALUES ('thr_kpi', ?, ?, ?, ?, ?)""",
        (customer["id"], "+5511999990000", now, now, now),
    )
    order1 = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 1000, "qty": 1}],
    )
    order2 = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 1000, "qty": 1}],
    )
    order3 = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 500, "qty": 1}],
    )
    conn.execute(
        "UPDATE orders SET created_at = ?, status = 'delivered', payment_status = 'confirmed' WHERE id = ?",
        (base, order1["id"]),
    )
    conn.execute(
        "UPDATE orders SET created_at = ?, status = 'delivered', payment_status = 'confirmed' WHERE id = ?",
        (base, order2["id"]),
    )
    conn.execute(
        "UPDATE orders SET created_at = ?, status = 'canceled', payment_status = 'pending' WHERE id = ?",
        (base, order3["id"]),
    )
    events = [
        (order1["id"], "paid_confirmed", base),
        (order1["id"], "ready", base + 10 * 60_000),
        (order1["id"], "out_for_delivery", base + 15 * 60_000),
        (order1["id"], "delivered", base + 25 * 60_000),
        (order2["id"], "paid_confirmed", base),
        (order2["id"], "ready", base + 20 * 60_000),
        (order2["id"], "out_for_delivery", base + 25 * 60_000),
        (order2["id"], "delivered", base + 65 * 60_000),
    ]
    for order_id, status, ts in events:
        conn.execute(
            """INSERT INTO order_events
               (id, order_id, from_status, to_status, actor, actor_ref, run_id, ts)
               VALUES (?, ?, NULL, ?, 'system', 'teste', NULL, ?)""",
            (uuid7(ts), order_id, status, ts),
        )
    for index, sentiment in enumerate(("positive", "positive", "neutral", "negative")):
        conn.execute(
            """INSERT INTO whatsapp_messages
               (id, thread_id, customer_id, direction, body, kind, sentiment, created_at)
               VALUES (?, 'thr_kpi', ?, 'in', ?, 'other', ?, ?)""",
            (uuid7(base + index), customer["id"], f"mensagem {index}", sentiment, base + index),
        )
    conn.commit()
    return conn


def test_estimativa_de_entrega_desde_a_confirmacao() -> None:
    conn = make_test_db()
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 2000, "qty": 1}],
    )
    now = int(time.time() * 1000)
    conn.execute(
        "UPDATE orders SET status = 'in_production' WHERE id = ?", (order["id"],)
    )
    conn.execute(
        """INSERT INTO order_events
           (id, order_id, from_status, to_status, actor, actor_ref, run_id, ts)
           VALUES (?, ?, NULL, 'paid_confirmed', 'system', 'teste', NULL, ?)""",
        (uuid7(now), order["id"], now - 20 * 60_000),
    )
    estimate = timing.delivery_estimate(conn, order["id"])
    assert estimate is not None
    assert estimate["estimate_minutes"] == 50
    assert 29 <= estimate["remaining_minutes"] <= 31
    assert estimate["closed"] is False

    kitchen.set_delivery_estimate_minutes(conn, 70)
    estimate = timing.delivery_estimate(conn, order["id"])
    assert 49 <= estimate["remaining_minutes"] <= 51

    conn.execute(
        "UPDATE orders SET status = 'delivered' WHERE id = ?", (order["id"],)
    )
    estimate = timing.delivery_estimate(conn, order["id"])
    assert estimate["closed"] is True
    assert estimate["remaining_minutes"] == 0
    conn.close()


def test_kpis_do_setor() -> None:
    conn = setup()
    data = kpis.sector_kpis(conn, days=30)

    assert data["orders"]["total"] == 3
    assert data["orders"]["delivered"] == 2
    assert data["orders"]["canceled"] == 1
    assert data["orders"]["revenue_cents"] == 2000
    assert data["orders"]["average_ticket_cents"] == 1000

    assert data["sentiment"] == {
        "positive": 2,
        "neutral": 1,
        "negative": 1,
        "total": 4,
        "positive_pct": 50,
        "neutral_pct": 25,
        "negative_pct": 25,
    }

    assert data["kitchen"]["count"] == 2
    assert data["kitchen"]["average_minutes"] == 15.0
    assert data["kitchen"]["fastest"]["number"] == 1
    assert data["kitchen"]["fastest"]["minutes"] == 10.0
    assert data["kitchen"]["slowest"]["number"] == 2
    assert data["kitchen"]["slowest"]["minutes"] == 20.0
    assert data["kitchen"]["on_time_pct"] == 100

    assert data["delivery"]["count"] == 2
    assert data["delivery"]["average_minutes"] == 25.0
    assert data["delivery"]["fastest"]["minutes"] == 10.0
    assert data["delivery"]["slowest"]["minutes"] == 40.0
    assert data["delivery"]["on_time_pct"] == 50

    assert data["total_time"]["average_minutes"] == 45.0
    assert data["total_time"]["fastest"]["minutes"] == 25.0
    assert data["total_time"]["slowest"]["minutes"] == 65.0
    assert data["peak"]["top"][0]["count"] == 3
    conn.close()
