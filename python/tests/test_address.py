import time

import pytest

from anota_core.db import make_test_db
from anota_core.kitchen import settings as kitchen
from anota_core.orders import address as order_address
from anota_core.orders import address_intent
from anota_core.orders.address_parse import parse_address
from anota_core.orders.repo import create_order, get_order, transition_order
from anota_core.outbox.repo import ensure_customer


def setup():
    conn = make_test_db()
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 2000, "qty": 1}],
    )
    return conn, customer, order


def test_salva_endereco_e_reutiliza() -> None:
    conn, customer, order = setup()
    saved = order_address.set_address(
        conn,
        order["id"],
        {
            "street": "Rua das Flores",
            "number": "123",
            "complement": "Apto 12",
            "district": "Centro",
            "city": "Rio de Janeiro",
            "state": "RJ",
            "postal_code": "20000-000",
        },
    )
    assert saved["street"] == "Rua das Flores"
    assert saved["number"] == "123"
    updated = conn.execute(
        "SELECT address_id FROM orders WHERE id = ?", (order["id"],)
    ).fetchone()
    assert updated["address_id"] == saved["id"]

    again = order_address.set_address(
        conn,
        order["id"],
        {
            "street": "Rua das Flores",
            "number": "123",
            "complement": "Apto 12",
            "district": "Centro",
            "city": "Rio de Janeiro",
            "state": "RJ",
            "postal_code": "20000-000",
        },
    )
    assert again["id"] == saved["id"]
    count = conn.execute("SELECT COUNT(*) AS n FROM addresses").fetchone()["n"]
    assert count == 1
    conn.close()


def test_atualiza_endereco_do_mesmo_pedido() -> None:
    conn, _, order = setup()
    first = order_address.set_address(
        conn,
        order["id"],
        {"street": "Rua A", "number": "10", "district": "Centro"},
    )
    second = order_address.set_address(
        conn,
        order["id"],
        {"street": "Rua B", "number": "20", "district": "Centro"},
    )
    assert second["id"] == first["id"]
    assert second["street"] == "Rua B"
    assert conn.execute("SELECT COUNT(*) AS n FROM addresses").fetchone()["n"] == 1
    conn.close()


def test_endereco_obrigatorio() -> None:
    conn, _, order = setup()
    with pytest.raises(order_address.AddressError):
        order_address.set_address(conn, order["id"], {"number": "10"})
    conn.close()


def test_extrai_endereco_da_mensagem() -> None:
    assert parse_address(["Rua das Flores, 123"]) == {
        "street": "Rua das Flores",
        "number": "123",
    }
    assert parse_address(["Avenida Brasil 456, Centro"]) == {
        "street": "Avenida Brasil",
        "number": "456",
    }
    assert parse_address(["bom dia, tudo bem?"]) is None


def test_captura_endereco_com_pedido_em_producao() -> None:
    conn, customer, order = setup()
    now = int(time.time() * 1000)
    conn.execute(
        """INSERT INTO whatsapp_threads
           (id, customer_id, phone_e164, last_seen_at, created_at, updated_at)
           VALUES ('thr_addr', ?, ?, ?, ?, ?)""",
        (customer["id"], customer["phone_e164"], now, now, now),
    )
    conn.execute(
        "UPDATE orders SET status = 'in_production' WHERE id = ?", (order["id"],)
    )
    result = address_intent.apply(
        conn, "thr_addr", ["Rua das Palmeiras, 45, Centro"]
    )
    assert result is not None
    assert result["number"] == order["number"]
    saved = order_address.address_for_order(conn, order["id"])
    assert saved["street"] == "Rua das Palmeiras"
    assert saved["number"] == "45"
    conn.close()


def test_mensagem_de_endereco_configuravel() -> None:
    conn = make_test_db()
    message = order_address.request_message(conn)
    assert "ponto de referência" in message
    assert "É para subir?" in message

    kitchen.set_request_reference(conn, False)
    kitchen.set_request_access(conn, False)
    message = order_address.request_message(conn)
    assert "ponto de referência" not in message
    assert "É para subir?" not in message
    assert "rua, número, bairro e cidade" in message
    conn.close()


def test_formata_endereco() -> None:
    text = order_address.format_address(
        {
            "street": "Rua das Flores",
            "number": "123",
            "complement": "Apto 12",
            "district": "Centro",
            "city": "Rio de Janeiro",
            "state": "RJ",
            "postal_code": "20000-000",
        }
    )
    assert "Rua das Flores 123 - Apto 12" in text
    assert "Centro - Rio de Janeiro/RJ" in text
    assert "CEP 20000-000" in text


def test_pedido_nao_vira_referencia_de_endereco() -> None:
    conn, customer, order = setup()
    now = int(time.time() * 1000)
    conn.execute(
        """INSERT INTO whatsapp_threads
           (id, customer_id, phone_e164, last_seen_at, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        ("thr_ref", customer["id"], "+5511999990000", now, now, now),
    )
    order_address.set_address(
        conn,
        order["id"],
        {"street": "Estrada Roberto Burle Marx", "number": "3801"},
    )
    assert address_intent.apply(
        conn, "thr_ref", ["Quero 3 império latão"]
    ) is None
    saved = order_address.address_for_order(conn, order["id"])
    assert saved["reference"] is None

    result = address_intent.apply(
        conn, "thr_ref", ["Clubinho Bar, 2 andar escada"]
    )
    assert result is not None
    saved = order_address.address_for_order(conn, order["id"])
    assert saved["reference"] == "Clubinho Bar"
    assert saved["access_notes"] == "2 andar escada"
    conn.close()


def test_referencia_e_acesso_atualizam_endereco_e_liberam_cozinha() -> None:
    conn, customer, order = setup()
    now = int(time.time() * 1000)
    conn.execute(
        """INSERT INTO whatsapp_threads
           (id, customer_id, phone_e164, last_seen_at, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        ("thr_addr", customer["id"], "+5511999990000", now, now, now),
    )
    conn.execute(
        "UPDATE orders SET fulfillment = 'delivery', payment_method = 'cash' WHERE id = ?",
        (order["id"],),
    )
    order_address.set_address(
        conn,
        order["id"],
        {"street": "Estrada Roberto Burle Marx", "number": "3801"},
    )
    transition_order(conn, order["id"], "quoted")
    transition_order(conn, order["id"], "awaiting_payment")
    conn.execute(
        "UPDATE orders SET address_pending = 1 WHERE id = ?", (order["id"],)
    )
    result = address_intent.apply(
        conn, "thr_addr", ["Clubinho Bar, 2 andar, escada"]
    )
    assert result is not None
    saved = order_address.address_for_order(conn, order["id"])
    assert saved["street"] == "Estrada Roberto Burle Marx"
    assert saved["reference"] == "Clubinho Bar"
    assert "2 andar" in saved["access_notes"]
    assert get_order(conn, order["id"])["status"] == "dispatched"
    conn.close()
