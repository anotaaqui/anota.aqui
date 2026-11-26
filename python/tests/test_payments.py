import pytest

from anota_core.db import make_test_db
from anota_core.fsm import OrderContext, PaymentEvidence, can_transition
from anota_core.orders.repo import create_order, get_order, transition_order
from anota_core.outbox.repo import ensure_customer
from anota_core.payments import service
from anota_core.payments.mercadopago import MercadoPagoClient
from anota_core.payments.settings import (
    PaymentPolicyError,
    configure_mercadopago,
    get_mercadopago_token,
    get_policy,
    set_manual_confirmation,
    set_pix_modal,
    set_policy,
    snapshot,
)


def setup_order(total_cents: int = 5480):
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


class FakeMercadoPago:
    def __init__(self, status: str = "pending", amount_cents: int | None = None) -> None:
        self.status = status
        self.amount_cents = amount_cents
        self.created = 0

    def __call__(self, method, url, body, headers):
        if method == "POST" and url.endswith("/v1/payments"):
            self.created += 1
            return 201, {
                "id": "mp_123",
                "status": "pending",
                "transaction_amount": 54.80,
                "date_of_expiration": "2026-11-26T15:30:00.000-03:00",
                "point_of_interaction": {
                    "transaction_data": {
                        "qr_code": "00020126TESTE",
                        "qr_code_base64": "QUJD",
                    }
                },
            }
        if method == "GET" and "/v1/payments/" in url:
            amount = self.amount_cents if self.amount_cents is not None else 5480
            return 200, {
                "id": "mp_123",
                "status": self.status,
                "transaction_amount": amount / 100,
                "fee_details": [{"amount": 0.54}],
                "transaction_details": {"net_received_amount": 54.26},
            }
        raise AssertionError(f"chamada inesperada: {method} {url}")


def test_politica_padrao_e_declaracao() -> None:
    conn, order = setup_order()
    policy = get_policy(conn)
    assert policy.mode == "manual"
    assert policy.allow_admin_declaration is True

    paid = service.declare_paid(
        conn, order["id"], declared_by="admin", declaration="Recebi o comprovante do Pix."
    )
    assert paid["status"] == "paid_confirmed"
    assert paid["payment_status"] == "confirmed"

    event = conn.execute(
        "SELECT source, actor, actor_ref FROM payment_events WHERE order_id = ?", (order["id"],)
    ).fetchone()
    assert event["source"] == "admin_declaration"
    assert event["actor"] == "human"
    assert event["actor_ref"] == "admin"
    conn.close()


def test_declaracao_exige_admin() -> None:
    conn, order = setup_order()
    with pytest.raises(PaymentPolicyError):
        service.declare_paid(conn, order["id"], declared_by="garcom", declaration="pago")
    conn.close()


def test_mercadopago_permite_confirmacao_manual_para_dinheiro() -> None:
    conn, order = setup_order()
    configure_mercadopago(conn, access_token="TEST-1234567890", sandbox=True)
    policy = set_policy(conn, mode="mercadopago")
    assert policy.allow_admin_declaration is False

    paid = service.declare_paid(
        conn, order["id"], declared_by="atendente", declaration="Cliente paga na entrega", method="cash"
    )
    assert paid["status"] == "paid_confirmed"
    assert paid["payment_status"] == "confirmed"
    assert paid["payment_method"] == "cash"
    conn.close()


def test_mercadopago_recusa_manual_desligada() -> None:
    conn, order = setup_order()
    configure_mercadopago(conn, access_token="TEST-1234567890", sandbox=True)
    set_policy(conn, mode="mercadopago")
    set_manual_confirmation(conn, False)
    with pytest.raises(PaymentPolicyError):
        service.declare_paid(conn, order["id"], declared_by="atendente", declaration="pago")
    conn.close()


def test_check_do_banco_impede_declaracao_no_mp() -> None:
    conn, _ = setup_order()
    with pytest.raises(Exception):
        conn.execute(
            "UPDATE payment_settings SET mode = 'mercadopago', allow_admin_declaration = 1 WHERE id = 1"
        )
    conn.close()


def test_token_cifrado_e_hint() -> None:
    conn, _ = setup_order()
    configure_mercadopago(conn, access_token="APP_USR-1234567890-abcdef", sandbox=False)
    policy = get_policy(conn)
    assert policy.mp_configured is True
    assert policy.mp_hint == "cdef"
    assert get_mercadopago_token(conn) == "APP_USR-1234567890-abcdef"
    conn.close()


def test_modal_de_pix_padrao_e_configuravel() -> None:
    conn, _ = setup_order()
    assert get_policy(conn).pix_modal is True

    policy = set_pix_modal(conn, False)
    assert policy.pix_modal is False
    assert snapshot(conn)["pix_modal"] is False

    set_pix_modal(conn, True)
    assert snapshot(conn)["pix_modal"] is True
    conn.close()


def test_cria_cobranca_e_reusa_pendente() -> None:
    conn, order = setup_order()
    configure_mercadopago(conn, access_token="TEST-1234567890", sandbox=True)
    set_policy(conn, mode="mercadopago")

    fake = FakeMercadoPago()
    client = MercadoPagoClient("TEST-1234567890", transport=fake)

    charge = service.create_charge(conn, order["id"], client=client)
    assert charge["provider"] == "mercadopago"
    assert charge["copy_paste"] == "00020126TESTE"
    assert charge["qr_image"].startswith("data:image/png;base64,")

    again = service.create_charge(conn, order["id"], client=client)
    assert again["charge_id"] == charge["charge_id"]
    assert fake.created == 1
    conn.close()


def test_poll_aprovado_confirma_pedido() -> None:
    conn, order = setup_order()
    configure_mercadopago(conn, access_token="TEST-1234567890")
    set_policy(conn, mode="mercadopago")

    fake = FakeMercadoPago()
    client = MercadoPagoClient("TEST-1234567890", transport=fake)
    charge = service.create_charge(conn, order["id"], client=client)

    fake.status = "approved"
    result = service.refresh_charge(conn, charge["charge_id"], client=client)

    assert result["status"] == "approved"
    updated = get_order(conn, order["id"])
    assert updated["status"] == "paid_confirmed"
    assert updated["payment_status"] == "confirmed"

    event = conn.execute(
        "SELECT source, actor FROM payment_events WHERE order_id = ?", (order["id"],)
    ).fetchone()
    assert event["source"] == "mercadopago_poll"
    assert event["actor"] == "provider"
    conn.close()


def test_poll_com_valor_divergente_nao_confirma() -> None:
    conn, order = setup_order()
    configure_mercadopago(conn, access_token="TEST-1234567890")
    set_policy(conn, mode="mercadopago")

    fake = FakeMercadoPago()
    client = MercadoPagoClient("TEST-1234567890", transport=fake)
    charge = service.create_charge(conn, order["id"], client=client)

    fake.status = "approved"
    fake.amount_cents = 100
    result = service.refresh_charge(conn, charge["charge_id"], client=client)

    assert result.get("mismatch") is True
    assert get_order(conn, order["id"])["status"] == "awaiting_payment"
    conn.close()


def test_poll_pendente_mantem_pedido() -> None:
    conn, order = setup_order()
    configure_mercadopago(conn, access_token="TEST-1234567890")
    set_policy(conn, mode="mercadopago")
    fake = FakeMercadoPago()
    client = MercadoPagoClient("TEST-1234567890", transport=fake)
    charge = service.create_charge(conn, order["id"], client=client)

    result = service.refresh_charge(conn, charge["charge_id"], client=client)
    assert result["status"] == "pending"
    assert get_order(conn, order["id"])["status"] == "awaiting_payment"
    conn.close()


def setup_draft_order():
    conn = make_test_db()
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[
            {"name": "X-Burguer", "unit_price_cents": 1890, "qty": 2},
            {"name": "Batata", "unit_price_cents": 1200, "qty": 1},
        ],
        delivery_fee_cents=500,
    )
    conn.execute(
        "UPDATE orders SET payment_method = 'pix_static' WHERE id = ?", (order["id"],)
    )
    return conn, order


def test_cobranca_e_confirmacao_a_partir_de_rascunho() -> None:
    conn, order = setup_draft_order()
    configure_mercadopago(conn, access_token="TEST-1234567890")
    set_policy(conn, mode="mercadopago")

    fake = FakeMercadoPago()
    client = MercadoPagoClient("TEST-1234567890", transport=fake)
    charge = service.create_charge(conn, order["id"], client=client)
    draft = get_order(conn, order["id"])
    assert draft["status"] == "draft"
    assert draft["payment_method"] == "pix_static"

    fake.status = "approved"
    result = service.refresh_charge(conn, charge["charge_id"], client=client)
    updated = get_order(conn, order["id"])
    assert result["status"] == "approved"
    assert updated["status"] == "paid_confirmed"
    assert updated["payment_status"] == "confirmed"
    conn.close()


def test_declaracao_confirma_pagamento_de_rascunho() -> None:
    conn, order = setup_draft_order()
    paid = service.declare_paid(
        conn,
        order["id"],
        declared_by="admin",
        declaration="Pix recebido.",
        method="pix_static",
    )
    assert paid["status"] == "paid_confirmed"
    assert paid["payment_status"] == "confirmed"
    conn.close()


def test_desconto_regenera_cobranca_pix() -> None:
    conn, order = setup_draft_order()
    configure_mercadopago(conn, access_token="TEST-1234567890")
    set_policy(conn, mode="mercadopago")

    fake = FakeMercadoPago()
    client = MercadoPagoClient("TEST-1234567890", transport=fake)
    first = service.create_charge(conn, order["id"], client=client)

    result = service.adjust_order(
        conn,
        order["id"],
        percent="10",
        reason="aniversário",
        client=client,
    )
    assert result["order"]["total_cents"] == 4932
    assert result["charge_changed"] is True
    assert result["charge"]["amount_cents"] == 4932
    old = service.get_charge(conn, first["charge_id"])
    assert old["status"] == "canceled"
    pending = service.pending_charge(conn, order["id"])
    assert pending["amount_cents"] == 4932
    assert fake.created == 2
    conn.close()


def test_fsm_provider_exige_evidencia() -> None:
    base = dict(status="awaiting_payment", payment_status="pending", expected_total_cents=1000)
    without = can_transition(OrderContext(actor="provider", **base), "paid_confirmed")
    assert without.code == "unverified_payment"

    wrong = can_transition(
        OrderContext(actor="provider", evidence=PaymentEvidence("mercadopago_poll", True, 900), **base),
        "paid_confirmed",
    )
    assert wrong.code == "amount_mismatch"

    good = can_transition(
        OrderContext(actor="provider", evidence=PaymentEvidence("mercadopago_poll", True, 1000), **base),
        "paid_confirmed",
    )
    assert good.ok

    agent = can_transition(OrderContext(actor="agent", **base), "paid_confirmed")
    assert agent.code == "requires_human"
