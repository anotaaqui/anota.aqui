import time

from anota_core.db import make_test_db
from anota_core.orders import correction
from anota_core.orders.repo import get_order
from anota_core.outbox.repo import ensure_customer
from anota_core.orders.repo import create_order


def setup():
    conn = make_test_db()
    now = int(time.time() * 1000)
    customer = ensure_customer(conn, "+55 11 99999-0000", "Thalita")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Extra de arroz", "unit_price_cents": 1700, "qty": 1}],
    )
    conn.execute(
        """UPDATE orders SET fulfillment = 'delivery', subtotal_cents = 1700,
                  delivery_fee_cents = 0, discount_cents = 1500, total_cents = 200
           WHERE id = ?""",
        (order["id"],),
    )
    conn.execute(
        """INSERT INTO whatsapp_threads
           (id, customer_id, phone_e164, last_seen_at, created_at, updated_at)
           VALUES ('thr_corr', ?, ?, ?, ?, ?)""",
        (customer["id"], "+5511999990000", now, now, now),
    )
    return conn, order


def test_inspeciona_total_inconsistente() -> None:
    conn, order = setup()
    info = correction.inspect_order(conn, order["id"])
    assert info["ok"] is False
    assert "desconto sem confirmação do operador" in info["issues"]
    assert "taxa de entrega padrão ausente" in info["issues"]
    assert info["total_cents"] == 2200
    conn.close()


def test_corrige_e_avisa_com_taxa(monkeypatch) -> None:
    conn, order = setup()
    monkeypatch.setattr(
        correction.ai_deepseek,
        "suggest_correction",
        lambda *args, **kwargs: (
            "Desculpe a informação errada. O total correto é R$ 22,00, "
            "com R$ 5,00 de taxa de entrega. Pode confirmar?"
        ),
    )
    monkeypatch.setattr(
        correction.ai_settings,
        "ready",
        lambda conn: True,
    )
    monkeypatch.setattr(correction.ai_settings, "get", lambda conn: object())
    monkeypatch.setattr(correction.ai_settings, "get_key", lambda conn: "sk-test")
    result = correction.correct_order(conn, order["id"], notify=True)
    assert result["changed"] is True
    assert result["previous_total_cents"] == 200
    assert result["total_cents"] == 2200
    updated = get_order(conn, order["id"])
    assert updated["discount_cents"] == 0
    assert updated["delivery_fee_cents"] == 500
    assert updated["total_cents"] == 2200
    item = conn.execute(
        "SELECT body, event_key FROM outbox_items WHERE id = ?",
        (result["message_id"],),
    ).fetchone()
    assert item["event_key"] == "correction"
    assert "R$ 22,00" in item["body"]
    assert "taxa de entrega" in item["body"]
    conn.close()


def test_desconto_sem_motivo_nao_vale() -> None:
    conn, order = setup()
    conn.execute(
        """INSERT INTO order_events
           (id, order_id, from_status, to_status, actor, actor_ref, ts, meta_json)
           VALUES ('ev_discount', ?, 'draft', 'draft', 'human', 'atendente:whatsapp', ?, ?)""",
        (
            order["id"],
            int(time.time() * 1000),
            '{"adjustment": "discount", "discount_cents": 1500, "reason": null}',
        ),
    )
    info = correction.inspect_order(conn, order["id"])
    assert "desconto sem confirmação do operador" in info["issues"]
    assert info["discount_cents"] == 0


def test_desconto_com_motivo_do_operador_e_preservado() -> None:
    conn, order = setup()
    conn.execute(
        """INSERT INTO order_events
           (id, order_id, from_status, to_status, actor, actor_ref, ts, meta_json)
           VALUES ('ev_discount_ok', ?, 'draft', 'draft', 'human', 'operador', ?, ?)""",
        (
            order["id"],
            int(time.time() * 1000),
            '{"adjustment": "discount", "discount_cents": 1500, "reason": "cliente fiel"}',
        ),
    )
    info = correction.inspect_order(conn, order["id"])
    assert "desconto sem confirmação do operador" not in info["issues"]
    assert info["discount_cents"] == 1500
    assert info["total_cents"] == 700


def test_correcao_forcada_reutiliza_a_mesma_mensagem() -> None:
    conn, order = setup()
    first = correction.correct_order(conn, order["id"], notify=True)
    assert first["message_id"] is not None
    conn.execute(
        "UPDATE outbox_items SET status = 'sent', sent_at = ? WHERE id = ?",
        (int(time.time() * 1000), first["message_id"]),
    )
    second = correction.correct_order(conn, order["id"], notify=True, force=True)
    assert second["changed"] is False
    assert second["message_id"] == first["message_id"]
    row = conn.execute(
        "SELECT status, body FROM outbox_items WHERE id = ?",
        (first["message_id"],),
    ).fetchone()
    assert row["status"] == "queued"
    assert "R$ 22,00" in row["body"]
    assert "desconto" not in row["body"].lower()
    conn.close()


def test_correcao_tem_texto_de_desculpa_sem_llm() -> None:
    conn, order = setup()
    info = correction.inspect_order(conn, order["id"])
    body = correction.correction_message(info)
    assert "Desculpe" in body
    assert "R$ 22,00" in body
    assert "taxa de entrega" in body
    conn.close()
