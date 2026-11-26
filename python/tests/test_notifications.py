from anota_core.db import make_test_db
from anota_core.notifications import notify_transition
from anota_core.orders.repo import create_order, get_order, transition_order
from anota_core.outbox.repo import ensure_customer
from anota_core.payments import service as payments
from anota_core.web.server import tracking_data


def setup():
    conn = make_test_db()
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "X-Burguer", "unit_price_cents": 1890, "qty": 2}, {"name": "Batata", "unit_price_cents": 1200, "qty": 1}],
        delivery_fee_cents=500,
    )
    transition_order(conn, order["id"], "quoted")
    transition_order(conn, order["id"], "awaiting_payment")
    return conn, order


def test_pagamento_cria_aviso() -> None:
    conn, order = setup()
    payments.declare_paid(conn, order["id"], declared_by="admin", declaration="Recebi o Pix.")

    item = conn.execute(
        "SELECT * FROM outbox_items WHERE order_id = ? AND event_key = 'paid'", (order["id"],)
    ).fetchone()
    assert item is not None
    assert item["status"] == "queued"
    assert "fila da cozinha" in item["body"]
    conn.close()


def test_saiu_para_entrega_cria_aviso_amigavel() -> None:
    conn, order = setup()
    payments.declare_paid(conn, order["id"], declared_by="admin", declaration="pago")

    for step in ("dispatched", "in_production", "ready", "out_for_delivery"):
        transition_order(conn, order["id"], step)
        notify_transition(conn, order["id"], step)

    item = conn.execute(
        "SELECT * FROM outbox_items WHERE order_id = ? AND event_key = 'out_for_delivery'",
        (order["id"],),
    ).fetchone()
    assert item is not None
    assert "saiu para entrega" in item["body"]
    assert "saiu para entrega" in item["body"]
    assert "Chega rapidinho" in item["body"]
    assert "Previsão" not in item["body"]
    assert "Pedido #" not in item["body"]

    # idempotente
    notify_transition(conn, order["id"], "out_for_delivery")
    total = conn.execute(
        "SELECT COUNT(*) AS n FROM outbox_items WHERE order_id = ? AND event_key = 'out_for_delivery'",
        (order["id"],),
    ).fetchone()["n"]
    assert total == 1
    conn.close()


def test_link_de_acompanhamento_no_aviso(monkeypatch) -> None:
    monkeypatch.setenv("ANOTA_PUBLIC_URL", "https://loja.example")
    conn, order = setup()
    payments.declare_paid(conn, order["id"], declared_by="admin", declaration="pago")

    for step in ("dispatched", "in_production", "ready", "out_for_delivery"):
        transition_order(conn, order["id"], step)
        notify_transition(conn, order["id"], step)

    token = get_order(conn, order["id"])["tracking_token"]
    item = conn.execute(
        "SELECT body FROM outbox_items WHERE order_id = ? AND event_key = 'out_for_delivery'",
        (order["id"],),
    ).fetchone()
    assert f"https://loja.example/track/{token}" in item["body"]
    conn.close()


def test_tracking_data() -> None:
    conn, order = setup()
    token = get_order(conn, order["id"])["tracking_token"]
    assert token and len(token) == 32

    data = tracking_data(conn, token)
    assert data is not None
    assert data["number"] == order["number"]
    assert data["status"] == "awaiting_payment"
    assert len(data["steps"]) == 5
    assert tracking_data(conn, "inexistente") is None
    conn.close()
