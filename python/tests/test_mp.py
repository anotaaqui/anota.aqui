from datetime import datetime

from anota_core.customers import payment_methods
from anota_core.db import make_test_db
from anota_core.orders.repo import create_order, get_order
from anota_core.outbox.repo import ensure_customer
from anota_core.payments import mp
from anota_core.payments.mercadopago import MercadoPagoClient
from anota_core.payments.settings import configure_mercadopago, set_auto_link_pix


class FakeMercadoPago:
    def __init__(self, order_id: str, order_number: int) -> None:
        self.order_id = order_id
        self.order_number = order_number
        self.calls = 0

    def __call__(self, method, url, body, headers):
        assert "payments/search" in url
        self.calls += 1
        return 200, {
            "paging": {"total": 2, "limit": 50, "offset": 0},
            "results": [
                {
                    "id": "mp_approved",
                    "status": "approved",
                    "transaction_amount": 54.80,
                    "fee_details": [{"amount": 0.54}],
                    "transaction_details": {"net_received_amount": 54.26},
                    "date_created": "2026-11-26T10:00:00.000-03:00",
                    "date_approved": "2026-11-26T10:00:10.000-03:00",
                    "external_reference": self.order_id,
                    "description": f"Pedido #{self.order_number}",
                    "payer": {
                        "email": "cliente@exemplo.com",
                        "first_name": "Ana",
                        "last_name": "Prado",
                        "id": "1000000001",
                        "identification": {"type": "CPF", "number": "12345678909"},
                        "phone": {"area_code": "11", "number": "988887777"},
                    },
                    "point_of_interaction": {
                        "type": "PSP_TRANSFER",
                        "transaction_data": {
                            "bank_info": {"payer": {"long_name": "Banco Exemplo S.A."}}
                        },
                    },
                    "payment_method": {"id": "pix"},
                },
                {
                    "id": "mp_pending",
                    "status": "pending",
                    "transaction_amount": 20.00,
                    "fee_details": [],
                    "date_created": "2026-11-25T18:00:00.000-03:00",
                    "description": "Venda no balcão",
                    "payment_method": {"id": "pix"},
                },
            ],
        }


class FakeStaticPix:
    def __init__(self, amount_cents: int = 1000, payer: dict | None = None) -> None:
        self.amount_cents = amount_cents
        self.payer = payer

    def __call__(self, method, url, body, headers):
        assert "payments/search" in url
        now = datetime.now().astimezone().isoformat(timespec="milliseconds")
        return 200, {
            "paging": {"total": 1, "limit": 50, "offset": 0},
            "results": [
                {
                    "id": "mp_static",
                    "status": "approved",
                    "transaction_amount": self.amount_cents / 100,
                    "fee_details": [],
                    "date_created": now,
                    "date_approved": now,
                    "payment_method": {"id": "pix"},
                    "payer": self.payer or {},
                }
            ],
        }


def setup():
    conn = make_test_db()
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "X-Burguer", "unit_price_cents": 5480, "qty": 1}],
    )
    configure_mercadopago(conn, access_token="TEST-1234567890")
    return conn, order


def test_pix_estatico_sem_vinculo_fica_para_vinculo_manual() -> None:
    conn = make_test_db()
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 1000, "qty": 1}],
    )
    conn.execute(
        "UPDATE orders SET payment_method = 'pix_static' WHERE id = ?", (order["id"],)
    )
    configure_mercadopago(conn, access_token="TEST-1234567890")
    fake = FakeStaticPix(1000)
    client = MercadoPagoClient("TEST-1234567890", transport=fake)

    result = mp.sync(conn, days=1, client=client)
    assert result["linked"] == 0
    assert get_order(conn, order["id"])["status"] == "draft"
    candidates = mp.candidates(conn, "mp_static")
    assert [candidate["id"] for candidate in candidates] == [order["id"]]

    updated = mp.link_transaction(conn, "mp_static", order["id"])
    assert updated["status"] == "paid_confirmed"
    assert updated["payment_status"] == "confirmed"
    assert updated["payment_method"] == "pix_static"
    linked = conn.execute(
        "SELECT order_id FROM mp_transactions WHERE id = 'mp_static'"
    ).fetchone()
    assert linked["order_id"] == order["id"]
    payments = conn.execute(
        "SELECT method, amount_cents, status FROM payments WHERE order_id = ?",
        (order["id"],),
    ).fetchall()
    assert [(row["method"], row["amount_cents"], row["status"]) for row in payments] == [
        ("pix_static", 1000, "confirmed")
    ]

    methods = payment_methods.methods_for_customer(conn, customer["id"])
    assert [method["method"] for method in methods] == ["pix_static"]

    again = mp.sync(conn, days=1, client=client)
    assert again["linked"] == 0
    assert get_order(conn, order["id"])["payment_status"] == "confirmed"
    conn.close()


def test_contexto_alerta_pix_a_menor() -> None:
    conn = make_test_db()
    customer = ensure_customer(conn, "+55 11 99999-0000", "Ana")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 1200, "qty": 1}],
    )
    conn.execute(
        "UPDATE orders SET payment_method = 'pix_static' WHERE id = ?", (order["id"],)
    )
    payment_methods.remember(
        conn,
        customer["id"],
        "pix_static",
        provider="mercadopago",
        payer_id="1000000001",
        payer_document="12345678909",
    )
    configure_mercadopago(conn, access_token="TEST-1234567890")
    payer = {
        "email": "cliente@exemplo.com",
        "first_name": "Ana",
        "last_name": "Prado",
        "id": "1000000001",
        "identification": {"type": "CPF", "number": "12345678909"},
    }
    client = MercadoPagoClient(
        "TEST-1234567890", transport=FakeStaticPix(1000, payer=payer)
    )
    mp.sync(conn, days=1, client=client)

    context = mp.payment_context(conn, "mp_static")
    anomaly = context["anomaly"]
    assert anomaly is not None
    assert anomaly["type"] == "underpaid"
    assert anomaly["expected_cents"] == 1200
    assert anomaly["paid_cents"] == 1000
    assert anomaly["difference_cents"] == 200
    assert anomaly["order"]["number"] == order["number"]

    try:
        mp.link_transaction(conn, "mp_static", order["id"])
    except ValueError as error:
        assert "não confere" in str(error)
    else:
        raise AssertionError("não deveria vincular valor divergente")
    conn.close()


def test_contexto_alerta_pix_a_maior() -> None:
    conn = make_test_db()
    customer = ensure_customer(conn, "+55 11 99999-0000", "Ana")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 800, "qty": 1}],
    )
    conn.execute(
        "UPDATE orders SET payment_method = 'pix_static' WHERE id = ?", (order["id"],)
    )
    payment_methods.remember(
        conn,
        customer["id"],
        "pix_static",
        provider="mercadopago",
        payer_id="1000000001",
        payer_document="12345678909",
    )
    configure_mercadopago(conn, access_token="TEST-1234567890")
    payer = {
        "email": "cliente@exemplo.com",
        "id": "1000000001",
        "identification": {"type": "CPF", "number": "12345678909"},
    }
    client = MercadoPagoClient(
        "TEST-1234567890", transport=FakeStaticPix(1000, payer=payer)
    )
    mp.sync(conn, days=1, client=client)

    context = mp.payment_context(conn, "mp_static")
    anomaly = context["anomaly"]
    assert anomaly is not None
    assert anomaly["type"] == "overpaid"
    assert anomaly["expected_cents"] == 800
    assert anomaly["paid_cents"] == 1000
    assert anomaly["difference_cents"] == 200
    conn.close()


def test_sync_reconhece_cliente_por_dados_do_pagador() -> None:
    conn = make_test_db()
    customer = ensure_customer(conn, "+55 11 99999-0000", "Ana")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 1000, "qty": 1}],
    )
    conn.execute(
        "UPDATE orders SET payment_method = 'cash' WHERE id = ?", (order["id"],)
    )
    payment_methods.remember(conn, customer["id"], "cash")
    payment_methods.remember(
        conn,
        customer["id"],
        "pix_static",
        provider="mercadopago",
        payer_id="1000000001",
        payer_document="12345678909",
        payer_email="cliente@exemplo.com",
    )
    configure_mercadopago(conn, access_token="TEST-1234567890")
    set_auto_link_pix(conn, True)
    payer = {
        "email": "cliente@exemplo.com",
        "first_name": "Ana",
        "last_name": "Prado",
        "id": "1000000001",
        "identification": {"type": "CPF", "number": "12345678909"},
        "phone": {"area_code": "11", "number": "988887777"},
    }
    client = MercadoPagoClient(
        "TEST-1234567890", transport=FakeStaticPix(1000, payer=payer)
    )

    result = mp.sync(conn, days=1, client=client)
    assert result["linked"] == 1
    updated = get_order(conn, order["id"])
    assert updated["status"] == "paid_confirmed"
    assert updated["payment_status"] == "confirmed"
    assert updated["payment_method"] == "pix_static"
    methods = payment_methods.methods_for_customer(conn, customer["id"])
    assert {method["method"] for method in methods} == {"cash", "pix_static"}
    conn.close()


def test_sync_importa_e_vincula_pedido() -> None:
    conn, order = setup()
    fake = FakeMercadoPago(order["id"], order["number"])
    client = MercadoPagoClient("TEST-1234567890", transport=fake)

    result = mp.sync(conn, days=30, client=client)
    assert result["synced"] == 2

    rows = {row["id"]: row for row in conn.execute("SELECT * FROM mp_transactions")}
    assert set(rows) == {"mp_approved", "mp_pending"}
    assert rows["mp_approved"]["status"] == "approved"
    assert rows["mp_approved"]["order_id"] == order["id"]
    assert rows["mp_approved"]["fee_cents"] == 54
    assert rows["mp_approved"]["net_cents"] == 5426
    assert rows["mp_approved"]["payer_name"] == "Ana Prado"
    assert rows["mp_approved"]["payer_document"] == "12345678909"
    assert rows["mp_approved"]["payer_document_type"] == "CPF"
    assert rows["mp_approved"]["payer_phone"] == "11988887777"
    assert rows["mp_approved"]["payer_id"] == "1000000001"
    assert rows["mp_approved"]["payer_bank"] == "Banco Exemplo S.A."
    assert rows["mp_pending"]["order_id"] is None

    # idempotente
    mp.sync(conn, days=30, client=client)
    total = conn.execute("SELECT COUNT(*) AS n FROM mp_transactions").fetchone()["n"]
    assert total == 2
    conn.close()


def test_stats_do_painel() -> None:
    conn, order = setup()
    fake = FakeMercadoPago(order["id"], order["number"])
    mp.sync(conn, days=30, client=MercadoPagoClient("TEST-1234567890", transport=fake))

    data = mp.stats(conn, days=30)
    assert data["source"] == "mercadopago"
    assert data["configured"] is True
    assert data["totals"]["count"] == 2
    assert data["totals"]["gross_cents"] == 5480 + 2000
    assert data["totals"]["fee_cents"] == 54
    assert data["totals"]["approved"] == 1
    assert len(data["series"]) == 14
    assert len(data["transactions"]) == 2
    conn.close()


def test_sync_marca_ambiente_de_producao() -> None:
    conn, order = setup()
    fake = FakeMercadoPago(order["id"], order["number"])
    mp.sync(conn, days=30, client=MercadoPagoClient("TEST-1234567890", transport=fake))

    rows = conn.execute("SELECT environment FROM mp_transactions").fetchall()
    assert {row["environment"] for row in rows} == {"production"}
    conn.close()


def test_sync_marca_ambiente_de_teste_no_sandbox() -> None:
    conn, order = setup()
    configure_mercadopago(conn, access_token="TEST-1234567890", sandbox=True)
    fake = FakeMercadoPago(order["id"], order["number"])
    mp.sync(conn, days=30, client=MercadoPagoClient("TEST-1234567890", transport=fake))

    rows = conn.execute("SELECT environment FROM mp_transactions").fetchall()
    assert {row["environment"] for row in rows} == {"test"}
    conn.close()


def test_demo_transactions() -> None:
    conn = make_test_db()
    created = mp.seed_demo_transactions(conn)
    assert created == 28

    data = mp.stats(conn, days=30)
    assert data["source"] == "demo"
    assert data["demo"] is True
    assert data["totals"]["count"] > 0
    assert data["totals"]["net_cents"] > 0
    conn.close()


def test_sem_transacoes() -> None:
    conn = make_test_db()
    data = mp.stats(conn, days=30)
    assert data["source"] == "empty"
    assert data["totals"]["count"] == 0
    conn.close()
