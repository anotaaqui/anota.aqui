from anota_core.db import make_test_db
from anota_core.mcp.server import handle_request
from anota_core.orders.repo import create_order, get_order, transition_order
from anota_core.outbox.repo import ensure_customer
from anota_core.payments.settings import (
    configure_mercadopago,
    set_manual_confirmation,
    set_policy,
)


def rpc(conn, method, params=None, request_id=1):
    response = handle_request(conn, {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}})
    assert response is not None
    return response


def call(conn, name, arguments):
    response = rpc(conn, "tools/call", {"name": name, "arguments": arguments})
    result = response["result"]
    text = result["content"][0]["text"]
    return result["isError"], text


def setup_order(conn):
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
    return order


def test_tools_list_manual_inclui_declaracao():
    conn = make_test_db()
    response = rpc(conn, "tools/list")
    names = [tool["name"] for tool in response["result"]["tools"]]
    assert "payments.declare_paid" in names
    assert "payments.status" in names
    assert "payments.create_charge" not in names
    conn.close()


def test_tools_list_mp_remove_declaracao():
    conn = make_test_db()
    configure_mercadopago(conn, access_token="TEST-1234567890")
    set_policy(conn, mode="mercadopago")

    response = rpc(conn, "tools/list")
    names = [tool["name"] for tool in response["result"]["tools"]]
    assert "payments.declare_paid" not in names
    assert "payments.status" in names
    conn.close()


def test_declaracao_via_mcp_confirma_pedido():
    conn = make_test_db()
    order = setup_order(conn)

    is_error, text = call(
        conn,
        "payments.declare_paid",
        {"order_id": order["id"], "declared_by": "admin", "declaration": "Recebi o comprovante."},
    )
    assert is_error is False, text
    assert get_order(conn, order["id"])["status"] == "paid_confirmed"
    conn.close()


def test_mp_recusa_declaracao_no_mcp():
    conn = make_test_db()
    order = setup_order(conn)
    configure_mercadopago(conn, access_token="TEST-1234567890")
    set_policy(conn, mode="mercadopago")
    set_manual_confirmation(conn, False)

    response = rpc(
        conn,
        "tools/call",
        {"name": "payments.declare_paid", "arguments": {"order_id": order["id"], "declared_by": "admin", "declaration": "pago"}},
    )
    assert response["error"]["code"] == -32602
    assert get_order(conn, order["id"])["status"] == "awaiting_payment"
    conn.close()


def test_payments_status():
    conn = make_test_db()
    order = setup_order(conn)
    is_error, text = call(conn, "payments.status", {"order_id": order["id"]})
    assert is_error is False
    assert '"mode": "manual"' in text
    assert '"declaration_allowed": true' in text
    conn.close()
