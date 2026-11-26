from anota_core.db import make_test_db
from anota_core.orders.repo import create_order
from anota_core.outbox.repo import ensure_customer
from anota_core.payments import mp
from anota_core.payments.mercadopago import MercadoPagoClient
from anota_core.payments.settings import configure_mercadopago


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
