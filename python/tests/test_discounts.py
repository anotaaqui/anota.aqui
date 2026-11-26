import json
import time

import pytest

from anota_core.db import make_test_db
from anota_core.orders import adjust as order_adjust
from anota_core.orders import discount_intent
from anota_core.orders.repo import create_order, get_order
from anota_core.outbox.repo import ensure_customer


def setup():
    conn = make_test_db()
    customer = ensure_customer(conn, "+55 21 99999-0000", "Cliente")
    now = int(time.time() * 1000)
    conn.execute(
        """INSERT INTO whatsapp_threads
           (id, customer_id, phone_e164, last_seen_at, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        ("thr_discount", customer["id"], "+5521999990000", now, now, now),
    )
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 5000, "qty": 1}],
    )
    conn.commit()
    return conn, order


def test_desconto_em_percentual_com_motivo() -> None:
    conn, order = setup()
    updated = order_adjust.apply_discount(
        conn, order["id"], percent="10", reason="aniversário"
    )
    assert updated["discount_cents"] == 500
    assert updated["total_cents"] == 4500
    event = conn.execute(
        """SELECT meta_json FROM order_events
           WHERE order_id = ? AND meta_json IS NOT NULL
           ORDER BY ts DESC LIMIT 1""",
        (order["id"],),
    ).fetchone()
    meta = json.loads(event["meta_json"])
    assert meta["adjustment"] == "discount"
    assert meta["previous_total_cents"] == 5000
    assert meta["percent"] == "10"
    assert meta["reason"] == "aniversário"
    conn.close()


def test_desconto_por_valor_final() -> None:
    conn, order = setup()
    updated = order_adjust.apply_discount(
        conn, order["id"], final_total_cents=3000, reason="cliente fiel"
    )
    assert updated["discount_cents"] == 2000
    assert updated["total_cents"] == 3000
    conn.close()


def test_desconto_por_valor_abatido() -> None:
    conn, order = setup()
    updated = order_adjust.apply_discount(
        conn, order["id"], discount_cents=500, reason="promoção"
    )
    assert updated["discount_cents"] == 500
    assert updated["total_cents"] == 4500
    conn.close()


def test_desconto_maior_que_total_falha() -> None:
    conn, order = setup()
    with pytest.raises(order_adjust.OrderAdjustError):
        order_adjust.apply_discount(conn, order["id"], discount_cents=6000)
    with pytest.raises(order_adjust.OrderAdjustError):
        order_adjust.apply_discount(conn, order["id"], final_total_cents=-1)
    conn.close()


def test_desconto_em_pedido_pago_falha() -> None:
    conn, order = setup()
    conn.execute("UPDATE orders SET payment_status = 'confirmed' WHERE id = ?", (order["id"],))
    with pytest.raises(order_adjust.OrderAdjustError):
        order_adjust.apply_discount(conn, order["id"], percent="10")
    conn.close()


def test_detecta_percentual_valor_final_e_desconto() -> None:
    percent = discount_intent.detect("Fica 10% de desconto, é aniversário")
    assert percent is not None
    assert percent["percent"] == "10"
    assert percent["reason"] == "aniversário"

    final = discount_intent.detect("Pode fechar em 45,00")
    assert final is not None
    assert final["final_total_cents"] == 4500

    abated = discount_intent.detect("Tira 5 reais de desconto, cliente fiel")
    assert abated is not None
    assert abated["discount_cents"] == 500
    assert abated["reason"] == "cliente fiel"


def test_detecta_valor_final_em_mensagem_de_cliente_fiel() -> None:
    proposal = discount_intent.detect(
        "Como sempre compra conosco, hoje seu pedido será apenas R$10, "
        "muito obrigado pela preferência Thalita."
    )
    assert proposal is not None
    assert proposal["final_total_cents"] == 1000
    assert proposal["reason"] == "cliente fiel"


def test_nao_detecta_negacao_ou_pergunta() -> None:
    assert discount_intent.detect("Sem desconto para esse pedido") is None
    assert discount_intent.detect("Tem desconto?") is None
    assert discount_intent.detect("Bom dia, tudo bem?") is None


def test_aplica_desconto_de_mensagem_do_atendente_e_mostra_total() -> None:
    conn, order = setup()
    result = discount_intent.apply(
        conn,
        "thr_discount",
        ["Fica 10% de desconto, é aniversário"],
    )
    assert result is not None
    assert result["previous_total_cents"] == 5000
    assert result["total_cents"] == 4500
    updated = get_order(conn, order["id"])
    assert updated["discount_cents"] == 500

    notification = conn.execute(
        "SELECT title, body FROM notifications WHERE kind = 'system' ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    assert notification["title"] == "Desconto aplicado"
    assert "Total era R$ 50,00" in notification["body"]
    assert "Novo total: R$ 45,00" in notification["body"]
    conn.close()


def test_mensagem_comum_nao_altera_pedido() -> None:
    conn, order = setup()
    assert discount_intent.apply(conn, "thr_discount", ["Bom dia, tudo bem?"]) is None
    assert get_order(conn, order["id"])["total_cents"] == 5000
    conn.close()
