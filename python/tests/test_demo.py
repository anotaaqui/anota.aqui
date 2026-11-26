from anota_core.db import make_test_db
from anota_core.orders.repo import create_order
from anota_core.outbox.repo import ensure_customer
from anota_core.payments import mp
from anota_core.web.server import purge_demo, seed_demo


def _count(conn, table: str) -> int:
    return conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]


def test_purge_remove_demonstracao_e_preserva_operacao_real() -> None:
    conn = make_test_db()
    seed_demo(conn)
    assert _count(conn, "orders") == 8
    assert _count(conn, "mp_transactions") == 28

    customer = ensure_customer(conn, "+55 11 98888-0000", "Cliente real")
    create_order(
        conn,
        customer_id=customer["id"],
        channel="panel",
        items=[{"name": "Prato real", "unit_price_cents": 3200, "qty": 1}],
        created_by="human",
    )

    removed = purge_demo(conn)
    assert removed["orders"] == 8
    assert removed["transactions"] == 28
    assert removed["remaining_orders"] == 1
    assert removed["catalog"] is False
    assert _count(conn, "orders") == 1
    assert _count(conn, "customers") == 1
    assert _count(conn, "items") > 0
    assert _count(conn, "mp_transactions") == 0
    conn.close()


def test_purge_banco_so_de_demonstracao_limpa_catalogo() -> None:
    conn = make_test_db()
    seed_demo(conn)

    removed = purge_demo(conn)
    assert removed["catalog"] is True
    assert removed["remaining_orders"] == 0
    for table in ("orders", "items", "categories", "customers", "outbox_items"):
        assert _count(conn, table) == 0, table
    conn.close()
