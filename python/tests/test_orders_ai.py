import time

from anota_core.ai import orders as ai_orders
from anota_core.ai import settings as ai_settings
from anota_core.db import make_test_db
from anota_core.orders import ai as orders_ai
from anota_core.whatsapp import contacts


def seed(conn):
    now = int(time.time() * 1000)
    conn.execute(
        "INSERT INTO stations (id, name, slug, kind, active, sort, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
        ("st_kitchen", "Cozinha", "cozinha", "kitchen", 1, 0, now, now),
    )
    conn.execute(
        "INSERT INTO categories (id, name, slug, sort, active, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
        ("cat_marmita", "Marmitas", "marmitas", 0, 1, now, now),
    )
    for item_id, name, price in (
        ("it_frango", "Frango grelhado", 2200),
        ("it_costela", "Costela", 2800),
    ):
        conn.execute(
            """INSERT INTO items
               (id, category_id, name, description, price_cents, station_id, active, sort, image_path,
                created_at, updated_at, image_url)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (item_id, "cat_marmita", name, "Arroz, feijão e salada", price, "st_kitchen", 1, 0, None, now, now, None),
        )
    conn.execute(
        "INSERT INTO customers (id, name, phone_e164, marketing_opt_in, created_at, updated_at) VALUES (?,?,?,?,?,?)",
        ("cus_1", "Thalita", "+5521980312450", 0, now, now),
    )
    conn.execute(
        """INSERT INTO whatsapp_threads
           (id, customer_id, phone_e164, last_seen_at, created_at, updated_at)
           VALUES (?,?,?,?,?,?)""",
        ("thr_1", "cus_1", "+5521980312450", now, now, now),
    )
    contacts.set_kind(conn, "cus_1", "customer")
    conn.commit()


def enable_ai(conn):
    ai_settings.update(conn, enabled=True, api_key="sk-test-1234567890")


def test_commit_calcula_preco_e_preserva_observacoes() -> None:
    conn = make_test_db()
    seed(conn)
    result = orders_ai.commit(
        conn,
        "thr_1",
        {
            "intent": "new_order",
            "items": [
                {"id": "it_frango", "qty": 2, "notes": "sem cebola"},
                {"id": "it_costela", "qty": 1, "notes": "bem passada"},
            ],
            "discount_cents": 400,
            "notes": "Entregar no portão",
        },
    )
    order = conn.execute("SELECT * FROM orders WHERE id = ?", (result["order_id"],)).fetchone()
    assert order["status"] == "awaiting_payment"
    assert order["subtotal_cents"] == 7200
    assert order["discount_cents"] == 400
    assert order["total_cents"] == 6800
    items = conn.execute(
        "SELECT name_snapshot, qty, notes, unit_price_cents FROM order_items WHERE order_id = ? ORDER BY name_snapshot",
        (result["order_id"],),
    ).fetchall()
    assert [row["notes"] for row in items] == ["bem passada", "sem cebola"]
    assert all(row["unit_price_cents"] in (2200, 2800) for row in items)
    conn.close()


def test_commit_ignora_item_fora_do_cardapio() -> None:
    conn = make_test_db()
    seed(conn)
    try:
        orders_ai.commit(
            conn,
            "thr_1",
            {"intent": "new_order", "items": [{"id": "it_falso", "qty": 1}]},
        )
    except orders_ai.OrderAIError as error:
        assert "sem itens" in str(error)
    else:
        raise AssertionError("deveria recusar item fora do cardápio")
    conn.close()


def test_detect_usa_llm_mas_calcula_no_banco(monkeypatch) -> None:
    conn = make_test_db()
    seed(conn)
    enable_ai(conn)

    monkeypatch.setattr(
        ai_orders,
        "extract",
        lambda *args, **kwargs: {
            "intent": "new_order",
            "reference_order": None,
            "items": [{"id": "it_frango", "qty": 2, "notes": "sem cebola"}],
            "notes": "Retirada",
            "fulfillment": "pickup",
            "discount_cents": 0,
            "stated_total_cents": None,
            "confidence": 0.9,
        },
    )
    proposal = orders_ai.detect(conn, "thr_1")
    assert proposal["intent"] == "new_order"
    assert proposal["items"][0]["unit_price_cents"] == 2200
    assert proposal["items"][0]["notes"] == "sem cebola"
    assert proposal["subtotal_cents"] == 4400
    assert proposal["total_cents"] == 4400
    conn.close()


def test_detect_aplica_total_informado_como_desconto(monkeypatch) -> None:
    conn = make_test_db()
    seed(conn)
    enable_ai(conn)

    monkeypatch.setattr(
        ai_orders,
        "extract",
        lambda *args, **kwargs: {
            "intent": "new_order",
            "reference_order": None,
            "items": [{"id": "it_frango", "qty": 2, "notes": None}],
            "notes": None,
            "fulfillment": "delivery",
            "discount_cents": 0,
            "stated_total_cents": 4000,
            "confidence": 0.9,
        },
    )
    proposal = orders_ai.detect(conn, "thr_1")
    assert proposal["subtotal_cents"] == 4400
    assert proposal["discount_cents"] == 400
    assert proposal["total_cents"] == 4000
    conn.close()
