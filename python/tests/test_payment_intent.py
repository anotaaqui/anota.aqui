import pytest
import time

from anota_core.db import make_test_db
from anota_core.orders import address as order_address
from anota_core.orders import delivery as delivery_module
from anota_core.orders import payment_intent
from anota_core.orders.repo import create_order, get_order, transition_order


def setup(conn):
    now = int(time.time() * 1000)
    conn.execute(
        "INSERT INTO customers (id, name, phone_e164, marketing_opt_in, created_at, updated_at) VALUES (?,?,?,?,?,?)",
        ("cus_pay", "Cliente", "+5521980312450", 0, now, now),
    )
    conn.execute(
        """INSERT INTO whatsapp_threads
           (id, customer_id, phone_e164, last_seen_at, created_at, updated_at)
           VALUES (?,?,?,?,?,?)""",
        ("thr_pay", "cus_pay", "+5521980312450", now, now, now),
    )
    order = create_order(
        conn,
        customer_id="cus_pay",
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 2200, "qty": 1}],
    )
    conn.commit()
    return order


def test_intencao_de_pagamento_mantem_rascunho_e_marca_pix() -> None:
    conn = make_test_db()
    order = setup(conn)
    moved = payment_intent.apply(conn, "thr_pay", ["vou pagar no pix"])
    assert moved is not None
    assert moved["moved"] is False
    assert moved["payment"] == "pix"
    updated = get_order(conn, order["id"])
    assert updated["status"] == "draft"
    assert updated["payment_method"] == "pix_static"
    assert updated["payment_status"] == "pending"
    conn.close()


def test_intencao_de_pagamento_mantem_orcado_ate_confirmar() -> None:
    conn = make_test_db()
    order = setup(conn)
    transition_order(conn, order["id"], "quoted")
    moved = payment_intent.apply(conn, "thr_pay", ["qual a chave pix?"])
    assert moved is not None
    updated = get_order(conn, order["id"])
    assert updated["status"] == "quoted"
    assert updated["payment_method"] == "pix_static"
    conn.close()


def test_intencao_ja_aguardando_e_idempotente() -> None:
    conn = make_test_db()
    order = setup(conn)
    transition_order(conn, order["id"], "quoted")
    transition_order(conn, order["id"], "awaiting_payment")
    moved = payment_intent.apply(conn, "thr_pay", ["vou pagar"])
    assert moved is not None
    assert moved["moved"] is False
    assert get_order(conn, order["id"])["status"] == "awaiting_payment"
    conn.close()


def test_entregador_espera_endereco_antes_da_cozinha() -> None:
    conn = make_test_db()
    order = setup(conn)
    moved = payment_intent.apply(
        conn,
        "thr_pay",
        ["tudo bem"],
        ["pode pagar ao entregador"],
    )
    assert moved is not None
    assert moved["started"] is False
    assert moved.get("awaiting_address") is True
    pending = get_order(conn, order["id"])
    assert pending["status"] == "awaiting_payment"
    assert pending["address_pending"] == 1
    assert pending["payment_method"] == "cash"
    assert pending["payment_status"] == "pending"

    order_address.set_address(
        conn,
        order["id"],
        {
            "street": "Rua das Flores",
            "number": "123",
            "reference": "Portão azul",
            "access_notes": "Apto 302, elevador",
        },
    )
    updated = get_order(conn, order["id"])
    assert updated["status"] == "dispatched"
    assert updated["address_pending"] == 0
    assert updated["payment_status"] == "pending"
    conn.close()


def test_cliente_nao_confirma_pagamento_so_por_dizer_que_pagou() -> None:
    conn = make_test_db()
    order = setup(conn)
    payment_intent.apply(conn, "thr_pay", ["já paguei, pode conferir"])
    current = get_order(conn, order["id"])
    assert current["payment_status"] == "pending"
    assert current["status"] != "paid_confirmed"
    conn.close()


def test_entregador_sozinho_escolhe_pagamento_na_entrega() -> None:
    conn = make_test_db()
    order = setup(conn)
    moved = payment_intent.apply(conn, "thr_pay", ["Entregador"])
    assert moved is not None
    assert moved["payment"] == "delivery"
    assert moved["method"] == "cash"
    assert moved["started"] is False
    pending = get_order(conn, order["id"])
    assert pending["status"] == "awaiting_payment"
    assert pending["address_pending"] == 1
    assert pending["payment_method"] == "cash"
    conn.close()


def test_fatura_so_confirma_na_entrega() -> None:
    conn = make_test_db()
    order = setup(conn)
    payment_intent.apply(conn, "thr_pay", ["tudo bem"], ["pode pagar ao entregador"])
    order_address.set_address(
        conn,
        order["id"],
        {"street": "Rua das Flores", "number": "123"},
    )
    before = get_order(conn, order["id"])
    assert before["status"] == "dispatched"
    assert before["payment_status"] == "pending"

    with pytest.raises(delivery_module.DeliveryPaymentError):
        delivery_module.settle(conn, order["id"])

    transition_order(conn, order["id"], "in_production")
    transition_order(conn, order["id"], "ready")
    transition_order(conn, order["id"], "out_for_delivery")
    with pytest.raises(delivery_module.DeliveryPaymentError):
        delivery_module.settle(conn, order["id"])

    transition_order(conn, order["id"], "delivered")
    after = delivery_module.settle(conn, order["id"])
    assert after["payment_status"] == "confirmed"
    payments = conn.execute("SELECT method, amount_cents, status FROM payments WHERE order_id = ?", (order["id"],)).fetchall()
    assert [(row["method"], row["amount_cents"], row["status"]) for row in payments] == [("cash", 2700, "confirmed")]
    conn.close()


def test_entregador_sem_confirmacao_nao_inicia() -> None:
    conn = make_test_db()
    order = setup(conn)
    moved = payment_intent.apply(
        conn,
        "thr_pay",
        ["quanto custa?"],
        ["pode pagar ao entregador"],
    )
    assert moved == {"delivery_pending": True}
    assert get_order(conn, order["id"])["status"] == "draft"
    conn.close()


def test_pix_escolhido_depois_da_oferta_de_entregador_nao_inicia_entrega() -> None:
    conn = make_test_db()
    order = setup(conn)
    moved = payment_intent.apply(
        conn,
        "thr_pay",
        ["vou pagar no pix"],
        ["pode pagar ao entregador"],
    )
    assert moved is not None
    assert moved["status"] == "draft"
    updated = get_order(conn, order["id"])
    assert updated["status"] == "draft"
    assert updated["payment_method"] == "pix_static"
    conn.close()


def test_conversa_comum_nao_move_pedido() -> None:
    conn = make_test_db()
    order = setup(conn)
    assert payment_intent.apply(conn, "thr_pay", ["bom dia, tudo bem?"]) is None
    assert get_order(conn, order["id"])["status"] == "draft"
    conn.close()
