import time

from anota_core.db import make_test_db
from anota_core.orders.repo import confirm_payment, create_order, get_order, transition_order
from anota_core.outbox.repo import ensure_customer
from anota_core.printing import service as printing


def setup():
    conn = make_test_db()
    now = int(time.time() * 1000)
    conn.execute(
        """INSERT INTO stations (id, name, slug, kind, active, sort, created_at, updated_at)
           VALUES ('st_cozinha', 'Cozinha', 'cozinha', 'kitchen', 1, 0, ?, ?)""",
        (now, now),
    )
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[
            {"name": "Frango à Milanesa", "unit_price_cents": 2400, "qty": 2, "notes": "sem feijão"},
            {"name": "Coca-Cola 2L", "unit_price_cents": 1790, "qty": 1},
        ],
        delivery_fee_cents=0,
    )
    transition_order(conn, order["id"], "quoted")
    transition_order(conn, order["id"], "awaiting_payment")
    confirm_payment(
        conn,
        order["id"],
        amount_cents=6590,
        method="pix_static",
        actor="human",
        actor_ref="admin",
        source="admin_declaration",
    )
    return conn, order


def test_pagamento_cria_comanda_automatica() -> None:
    conn, order = setup()
    jobs = conn.execute(
        "SELECT * FROM print_jobs WHERE order_id = ?", (order["id"],)
    ).fetchall()
    assert len(jobs) == 1
    job = dict(jobs[0])
    assert job["status"] == "queued"
    assert "PEDIDO #" in job["preview"]
    assert "2x Frango à Milanesa" in job["preview"]
    assert "sem feijão" in job["preview"]
    assert "Total: R$ 65,90" in job["preview"]
    assert "PAGO (PIX)" in job["preview"]
    conn.close()


def test_comanda_idempotente_e_impressao() -> None:
    conn, order = setup()
    assert printing.on_order_new(conn, order["id"]) is None
    jobs = conn.execute(
        "SELECT id FROM print_jobs WHERE order_id = ?", (order["id"],)
    ).fetchall()
    assert len(jobs) == 1

    printing.set_config(conn, printer="Impressora Teste", enabled=True, copies=1)
    calls = []

    def transport(printer, text, copies):
        calls.append((printer, text, copies))

    job = printing.print_job(conn, jobs[0]["id"], transport=transport)
    assert job["status"] == "printed"
    assert calls and calls[0][0] == "Impressora Teste"
    assert "PEDIDO #" in calls[0][1]
    conn.close()


def test_sem_impressora_fica_na_fila_e_avisa() -> None:
    conn = make_test_db()
    now = int(time.time() * 1000)
    conn.execute(
        """INSERT INTO stations (id, name, slug, kind, active, sort, created_at, updated_at)
           VALUES ('st_cozinha', 'Cozinha', 'cozinha', 'kitchen', 1, 0, ?, ?)""",
        (now, now),
    )
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 2000, "qty": 1}],
    )
    conn.execute("UPDATE orders SET status = 'paid_confirmed', payment_status = 'confirmed' WHERE id = ?", (order["id"],))
    job = printing.on_order_new(conn, order["id"])
    assert job is not None
    assert job["status"] == "queued"
    alert = conn.execute(
        "SELECT title, body FROM notifications WHERE kind = 'system' AND ref = ?",
        (f"print:no-printer:{order['id']}",),
    ).fetchone()
    assert alert is not None
    assert "aguardando impressora" in alert["body"]
    conn.close()
