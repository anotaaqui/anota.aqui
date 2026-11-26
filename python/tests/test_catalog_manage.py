import time

from anota_core.catalog import manage
from anota_core.catalog.context import menu_context
from anota_core.db import make_test_db


def setup():
    conn = make_test_db()
    now = int(time.time() * 1000)
    conn.execute(
        """INSERT INTO categories
           (id, name, slug, sort, active, created_at, updated_at)
           VALUES ('cat_1', 'Pratos', 'pratos', 0, 1, ?, ?)""",
        (now, now),
    )
    conn.execute(
        """INSERT INTO items
           (id, category_id, name, description, price_cents, station_id,
            active, sort, created_at, updated_at)
           VALUES ('it_1', 'cat_1', 'Frango grelhado', 'Com arroz e feijão',
                   2200, NULL, 1, 0, ?, ?)""",
        (now, now),
    )
    return conn


def test_desativar_item_nao_apaga_e_some_do_cardapio() -> None:
    conn = setup()
    result = manage.set_item_active(conn, "it_1", False)
    assert result["active"] is False
    row = conn.execute("SELECT active, name FROM items WHERE id = 'it_1'").fetchone()
    assert row is not None
    assert row["active"] == 0
    assert row["name"] == "Frango grelhado"
    assert menu_context(conn) == []

    result = manage.set_item_active(conn, "it_1", True)
    assert result["active"] is True
    assert conn.execute(
        "SELECT active FROM items WHERE id = 'it_1'"
    ).fetchone()["active"] == 1
    menu = menu_context(conn)
    assert menu and menu[0]["items"][0]["name"] == "Frango grelhado"
    conn.close()


def test_item_inexistente_falha() -> None:
    conn = setup()
    try:
        manage.set_item_active(conn, "it_x", False)
    except ValueError as error:
        assert "não encontrado" in str(error)
    else:
        raise AssertionError("deveria falhar para item inexistente")
    conn.close()
