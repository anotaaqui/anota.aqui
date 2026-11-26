import time

from anota_core.db import make_test_db
from anota_core.orders import refunds
from anota_core.orders.repo import create_order, get_order
from anota_core.outbox.repo import ensure_customer
from anota_core.whatsapp import auto_reply, composer, flow


def setup():
    conn = make_test_db()
    now = int(time.time() * 1000)
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    conn.execute(
        """INSERT INTO whatsapp_threads
           (id, customer_id, phone_e164, last_seen_at, created_at, updated_at)
           VALUES ('thr_flow', ?, ?, ?, ?, ?)""",
        (customer["id"], "+5511999990000", now, now, now),
    )
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 2000, "qty": 1}],
    )
    return conn, customer, order


def test_cancelamento_do_operador_inicia_pos_venda(monkeypatch) -> None:
    conn, customer, order = setup()
    result = refunds.cancel_order(conn, order["id"], reason="teste", notify=True)
    assert result["status"] == "canceled"
    assert flow.state(conn, "thr_flow") == "retention"

    item = conn.execute(
        "SELECT body, event_key FROM outbox_items WHERE id = ?",
        (result["message_id"],),
    ).fetchone()
    assert item["event_key"] == "canceled"
    assert item["body"] == flow.RETENTION_MESSAGE
    assert "ajustar o pedido" in item["body"]
    assert get_order(conn, order["id"])["status"] == "canceled"

    sent = []
    monkeypatch.setattr(
        composer,
        "auto_reply_job",
        lambda body, **kwargs: sent.append(body) or {"sent": True},
    )
    outcome = auto_reply._process(conn, "thr_flow", "msg_nao", "não")
    assert outcome is not None
    assert outcome["kind"] == "retention_closed"
    assert sent == [flow.CLOSED_MESSAGE]
    assert flow.state(conn, "thr_flow") == "closed"

    assert auto_reply._process(conn, "thr_flow", "msg_xyz", "xyz") is None
    assert len(sent) == 1
    assert flow.state(conn, "thr_flow") == "closed"

    reopened = auto_reply._process(conn, "thr_flow", "msg_oi", "oi")
    assert reopened is not None
    assert reopened["kind"] == "greeting"
    assert "comida" in sent[-1]
    assert "Marmita" in sent[-1]
    assert sent[-1].endswith("O que você quer pedir hoje?")
    assert flow.state(conn, "thr_flow") == "normal"
    conn.close()


def test_pos_venda_aceita_retomada(monkeypatch) -> None:
    conn, _, _ = setup()
    flow.start_retention(conn, "thr_flow")
    sent = []
    monkeypatch.setattr(
        composer,
        "auto_reply_job",
        lambda body, **kwargs: sent.append(body) or {"sent": True},
    )
    outcome = auto_reply._process(conn, "thr_flow", "msg_sim", "sim")
    assert outcome is not None
    assert outcome["kind"] == "retention_accept"
    assert "Claro!" in sent[0]
    assert flow.state(conn, "thr_flow") == "normal"
    conn.close()


def test_cancelamento_sem_aviso_nao_enfileira_mensagem() -> None:
    conn, _, order = setup()
    result = refunds.cancel_order(conn, order["id"], notify=False)
    assert result["message_id"] is None
    assert flow.state(conn, "thr_flow") == "retention"
    count = conn.execute(
        "SELECT COUNT(*) AS n FROM outbox_items WHERE event_key = 'canceled'"
    ).fetchone()["n"]
    assert count == 0
    conn.close()
