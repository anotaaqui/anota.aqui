import time

import pytest

from anota_core.db import make_test_db
from anota_core.orders import address as order_address
from anota_core.orders.repo import create_order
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
