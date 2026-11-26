from anota_core.db import make_test_db
from anota_core.maps import data as map_data
from anota_core.orders import address as order_address
from anota_core.orders.repo import create_order
from anota_core.outbox.repo import ensure_customer


def test_pontos_do_mapa_por_filtro() -> None:
    conn = make_test_db()
    customer = ensure_customer(conn, "+55 11 99999-0000", "Joao")
    order = create_order(
        conn,
        customer_id=customer["id"],
        channel="whatsapp",
        items=[{"name": "Marmita", "unit_price_cents": 2000, "qty": 1}],
    )
    conn.execute(
        "UPDATE orders SET status = 'in_production' WHERE id = ?", (order["id"],)
    )
    order_address.set_address(
        conn,
        order["id"],
        {
            "street": "Rua das Flores",
            "number": "123",
            "district": "Centro",
            "city": "Rio de Janeiro",
            "state": "RJ",
            "lat": -22.9068,
            "lng": -43.1729,
        },
    )

    todo = map_data.map_points(conn, "todo")
    assert todo["filter"] == "todo"
    assert [item["number"] for item in todo["orders"]] == [order["number"]]
    assert todo["orders"][0]["address"]["street"] == "Rua das Flores"
    assert todo["customers"] == []
    assert todo["counts"]["todo"] == 1

    customers = map_data.map_points(conn, "customers")
    assert [item["name"] for item in customers["customers"]] == ["Joao"]
    assert customers["orders"] == []
    conn.close()
