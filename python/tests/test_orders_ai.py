import time

from anota_core.ai import orders as ai_orders
from anota_core.ai import settings as ai_settings
from anota_core.db import make_test_db
from anota_core.orders import ai as orders_ai
from anota_core.orders.repo import get_order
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
    assert order["status"] == "draft"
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


def test_commit_salva_endereco_do_pedido() -> None:
    conn = make_test_db()
    seed(conn)
    result = orders_ai.commit(
        conn,
        "thr_1",
        {
            "intent": "new_order",
            "items": [{"id": "it_frango", "qty": 1}],
            "address": {
                "street": "Rua das Palmeiras",
                "number": "45",
                "district": "Centro",
                "city": "Niterói",
                "state": "RJ",
            },
        },
    )
    order = get_order(conn, result["order_id"])
    assert order["address_id"]
    address = conn.execute(
        "SELECT street, number, city FROM addresses WHERE id = ?",
        (order["address_id"],),
    ).fetchone()
    assert address["street"] == "Rua das Palmeiras"
    assert address["number"] == "45"
    assert address["city"] == "Niterói"
    conn.close()


def test_auto_create_cria_pedido_quando_nao_existe(monkeypatch) -> None:
    conn = make_test_db()
    seed(conn)
    enable_ai(conn)
    monkeypatch.setattr(
        orders_ai,
        "detect",
        lambda *args, **kwargs: {
            "intent": "new_order",
            "items": [{"item_id": "it_frango", "qty": 2, "notes": "sem cebola"}],
            "notes": None,
            "delivery_fee_cents": 0,
            "discount_cents": 0,
            "reference_order": None,
        },
    )
    created = orders_ai.auto_create(conn, "thr_1", ["quero duas marmitas de frango"])
    assert created is not None
    assert created["auto"] is True
    order = get_order(conn, created["order_id"])
    assert order["status"] == "draft"
    assert order["subtotal_cents"] == 4400
    conn.close()


def test_auto_create_atualiza_pedido_editavel_sem_duplicar(monkeypatch) -> None:
    conn = make_test_db()
    seed(conn)
    enable_ai(conn)
    monkeypatch.setattr(
        orders_ai,
        "detect",
        lambda *args, **kwargs: {
            "intent": "new_order",
            "items": [{"item_id": "it_frango", "qty": 1, "notes": None}],
            "notes": None,
            "delivery_fee_cents": 0,
            "discount_cents": 0,
            "reference_order": None,
        },
    )
    first = orders_ai.auto_create(conn, "thr_1", ["quero frango"])
    assert first is not None
    monkeypatch.setattr(
        orders_ai,
        "detect",
        lambda *args, **kwargs: {
            "intent": "new_order",
            "items": [{"item_id": "it_costela", "qty": 2, "notes": "bem passada"}],
            "notes": "Retirada",
            "delivery_fee_cents": 0,
            "discount_cents": 0,
            "reference_order": None,
        },
    )
    second = orders_ai.auto_create(conn, "thr_1", ["quero costela"])
    assert second is not None
    assert conn.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"] == 1
    order = get_order(conn, first["order_id"])
    assert order["subtotal_cents"] == 5600
    items = conn.execute("SELECT name_snapshot, qty FROM order_items WHERE order_id = ?", (order["id"],)).fetchall()
    assert [(row["name_snapshot"], row["qty"]) for row in items] == [("Costela", 2)]
    conn.close()


def test_auto_create_nao_mexe_em_pedido_em_producao(monkeypatch) -> None:
    conn = make_test_db()
    seed(conn)
    enable_ai(conn)
    created = orders_ai.commit(
        conn,
        "thr_1",
        {"intent": "new_order", "items": [{"id": "it_frango", "qty": 1}]},
    )
    conn.execute("UPDATE orders SET status = 'in_production' WHERE id = ?", (created["order_id"],))
    conn.commit()
    monkeypatch.setattr(orders_ai, "detect", lambda *args, **kwargs: {"intent": "new_order", "items": []})
    assert orders_ai.auto_create(conn, "thr_1", ["quero outro pedido"]) is None
    conn.close()


def test_auto_create_nao_cria_pedido_para_consulta_de_cardapio(monkeypatch) -> None:
    conn = make_test_db()
    seed(conn)
    enable_ai(conn)
    called = {"n": 0}

    def fake_detect(*args, **kwargs):
        called["n"] += 1
        return {
            "intent": "new_order",
            "items": [{"item_id": "it_frango", "qty": 1}],
            "notes": None,
            "delivery_fee_cents": 0,
            "discount_cents": 0,
            "reference_order": None,
        }

    monkeypatch.setattr(orders_ai, "detect", fake_detect)
    assert (
        orders_ai.auto_create(
            conn, "thr_1", ["quero ver todas as opções de comidas e bebidas"]
        )
        is None
    )
    assert called["n"] == 0
    assert conn.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"] == 0
    conn.close()


def test_cancelamento_solicitado_pelo_cliente() -> None:
    from anota_core.orders import cancel_intent

    conn = make_test_db()
    seed(conn)
    result = orders_ai.commit(
        conn,
        "thr_1",
        {
            "intent": "new_order",
            "items": [{"id": "it_frango", "qty": 1}],
        },
    )
    cancelled = cancel_intent.apply(conn, "thr_1", ["cancela o pedido"])
    assert cancelled is not None
    assert cancelled["number"] == result["number"]
    order = get_order(conn, result["order_id"])
    assert order["status"] == "canceled"
    conn.close()


def test_auto_create_ignora_conversa_comum(monkeypatch) -> None:
    conn = make_test_db()
    seed(conn)
    enable_ai(conn)
    called = {"n": 0}
    monkeypatch.setattr(orders_ai, "detect", lambda *args, **kwargs: called.__setitem__("n", called["n"] + 1))
    assert orders_ai.auto_create(conn, "thr_1", ["bom dia, tudo bem?"]) is None
    assert called["n"] == 0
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
