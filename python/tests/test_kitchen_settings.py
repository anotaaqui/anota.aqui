from anota_core.db import make_test_db
from anota_core.kitchen import settings as kitchen


def test_tolerancias_padrao_e_configuraveis() -> None:
    conn = make_test_db()
    data = kitchen.snapshot(conn)
    assert data["tolerance_minutes"] == 25
    assert data["delivery_tolerance_minutes"] == 30

    kitchen.set_tolerance_minutes(conn, 15)
    kitchen.set_delivery_tolerance_minutes(conn, 45)
    data = kitchen.snapshot(conn)
    assert data["tolerance_minutes"] == 15
    assert data["delivery_tolerance_minutes"] == 45

    kitchen.set_tolerance_minutes(conn, 1)
    kitchen.set_delivery_tolerance_minutes(conn, 999)
    data = kitchen.snapshot(conn)
    assert data["tolerance_minutes"] == 5
    assert data["delivery_tolerance_minutes"] == 240
    conn.close()
