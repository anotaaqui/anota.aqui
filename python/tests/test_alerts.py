from datetime import datetime, timedelta, timezone

from anota_core import alerts
from anota_core.db import make_test_db
from anota_core.orders.repo import create_order
from anota_core.outbox.repo import ensure_customer
from anota_core.payments import mp
from anota_core.payments.mercadopago import MercadoPagoClient
from anota_core.payments.settings import configure_mercadopago
from anota_core.web.server import simulate_pix


def _stamp() -> str:
    return datetime.now(timezone(timedelta(hours=-3))).strftime("%Y-%m-%dT%H:%M:%S.000-03:00")


class FakeLive:
    def __init__(self) -> None:
        self.status = "pending"
        self.payer: dict = {}

    def __call__(self, method, url, body, headers):
        status = self.status
        return 200, {
            "paging": {"total": 1, "limit": 50, "offset": 0},
            "results": [
                {
                    "id": "mp_live_1",
                    "status": status,
                    "transaction_amount": 25.90,
                    "fee_details": [{"amount": 0.26}],
                    "transaction_details": {"net_received_amount": 25.64},
                    "date_created": _stamp(),
                    "date_approved": _stamp() if status == "approved" else None,
                    "description": "Pix no balcão",
                    "payer": self.payer,
                    "payment_method": {"id": "pix"},
                }
            ],
        }


def setup():
    conn = make_test_db()
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    create_order(
        conn,
        customer_id=customer["id"],
        channel="panel",
        items=[{"name": "X-Burguer", "unit_price_cents": 1890, "qty": 1}],
    )
    configure_mercadopago(conn, access_token="TEST-1234567890")
    return conn


def test_alerts_basico() -> None:
    conn = make_test_db()
    first = alerts.add(conn, kind="system", ref="x", title="Teste", body="ok")
    duplicate = alerts.add(conn, kind="system", ref="x", title="Teste", body="ok")
    assert first is not None
    assert duplicate is None
    assert alerts.unread_count(conn) == 1
    items = alerts.list_recent(conn)
    assert items[0]["title"] == "Teste"
    alerts.mark_all_read(conn)
    assert alerts.unread_count(conn) == 0
    conn.close()


def test_remove_e_limpar_notificacoes() -> None:
    conn = setup()
    first = alerts.add(conn, kind="system", ref="a", title="A", body="ok")
    alerts.add(conn, kind="system", ref="b", title="B", body="ok")

    assert alerts.remove(conn, first["id"]) is True
    assert alerts.remove(conn, "nao-existe") is False
    assert alerts.unread_count(conn) == 1

    assert alerts.clear(conn) == 1
    assert alerts.unread_count(conn) == 0
    assert alerts.list_recent(conn) == []
    conn.close()


def test_importacao_inicial_nao_notifica() -> None:
    conn = setup()
    fake = FakeLive()
    mp.sync(conn, days=1, client=MercadoPagoClient("TEST", transport=fake))
    assert alerts.unread_count(conn) == 0
    conn.close()


def test_primeiro_sync_apos_configurar_notifica_pix_novo() -> None:
    conn = setup()
    fake = FakeLive()
    fake.status = "approved"
    client = MercadoPagoClient("TEST", transport=fake)
    now = int(datetime.now().timestamp() * 1000)

    result = mp.sync(conn, days=1, client=client, notify_since=now - 60_000)
    assert result["notified"] == 1
    assert alerts.unread_count(conn) == 1
    conn.close()


def test_pix_aprovado_notifica_uma_vez() -> None:
    conn = setup()
    fake = FakeLive()
    client = MercadoPagoClient("TEST", transport=fake)

    mp.sync(conn, days=1, client=client)
    conn.execute("UPDATE mp_sync_state SET last_sync_at = ? WHERE id = 1", (int(datetime.now().timestamp() * 1000) - 60_000,))

    fake.status = "approved"
    result = mp.sync(conn, days=1, client=client)
    assert result["notified"] == 1
    assert alerts.unread_count(conn) == 1

    items = alerts.list_recent(conn)
    assert items[0]["kind"] == "mp_pix"
    assert "sem vínculo" in items[0]["body"]
    assert "25,90" in items[0]["body"]

    # nova sincronização não duplica
    mp.sync(conn, days=1, client=client)
    assert alerts.unread_count(conn) == 1
    conn.close()


def test_notificacao_e_enriquecida_com_dados_do_pagador() -> None:
    conn = setup()
    fake = FakeLive()
    fake.status = "approved"
    client = MercadoPagoClient("TEST", transport=fake)
    now = int(datetime.now().timestamp() * 1000)
    mp.sync(conn, days=1, client=client, notify_since=now - 60_000)

    items = alerts.list_recent(conn)
    assert items[0]["payload"]["payer_name"] is None
    assert "Pagador não identificado" in items[0]["body"]

    fake.payer = {
        "first_name": "Ana",
        "last_name": "Prado",
        "identification": {"type": "CPF", "number": "12345678909"},
        "phone": {"area_code": "11", "number": "988887777"},
    }
    conn.execute(
        "UPDATE mp_sync_state SET last_sync_at = ? WHERE id = 1", (now - 60_000,)
    )
    mp.sync(conn, days=1, client=client)

    items = alerts.list_recent(conn)
    assert items[0]["payload"]["payer_name"] == "Ana Prado"
    assert items[0]["payload"]["payer_document"] == "123.456.789-09"
    assert items[0]["payload"]["payer_phone"] == "11988887777"
    assert "Ana Prado" in items[0]["body"]
    assert alerts.unread_count(conn) == 1
    conn.close()


def test_simular_pix() -> None:
    conn = setup()
    result = simulate_pix(conn)
    assert result["ok"] is True
    assert alerts.unread_count(conn) == 1
    items = alerts.list_recent(conn)
    assert items[0]["title"] == "Pix recebido"
    conn.close()
