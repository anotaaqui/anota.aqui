from anota_core.db import make_test_db
from anota_core.kitchen import settings as kitchen


def test_tolerancias_padrao_e_configuraveis() -> None:
    conn = make_test_db()
    data = kitchen.snapshot(conn)
    assert data["tolerance_minutes"] == 25
    assert data["delivery_tolerance_minutes"] == 30
    assert data["delivery_estimate_minutes"] == 50
    assert data["request_reference"] is True
    assert data["request_access"] is True

    kitchen.set_tolerance_minutes(conn, 15)
    kitchen.set_delivery_tolerance_minutes(conn, 45)
    kitchen.set_delivery_estimate_minutes(conn, 70)
    kitchen.set_request_reference(conn, False)
    kitchen.set_request_access(conn, False)
    data = kitchen.snapshot(conn)
    assert data["tolerance_minutes"] == 15
    assert data["delivery_tolerance_minutes"] == 45
    assert data["delivery_estimate_minutes"] == 70
    assert data["request_reference"] is False
    assert data["request_access"] is False

    kitchen.set_tolerance_minutes(conn, 1)
    kitchen.set_delivery_tolerance_minutes(conn, 999)
    kitchen.set_delivery_estimate_minutes(conn, 999)
    data = kitchen.snapshot(conn)
    assert data["tolerance_minutes"] == 5
    assert data["delivery_tolerance_minutes"] == 240
    assert data["delivery_estimate_minutes"] == 180
    conn.close()
