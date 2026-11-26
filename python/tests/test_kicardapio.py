from anota_core.catalog import kicardapio
from anota_core.db import make_test_db


def payload(name: str = "Toca do sabor") -> dict:
    return {
        "restaurant": {"name": name, "slug": "toca-do-sabor", "description": "Comida caseira"},
        "categories": [
            {"id": "c1", "name": "Pratos", "sort_order": 0},
            {"id": "c2", "name": "Bebidas", "sort_order": 1},
        ],
        "products": [
            {
                "id": "p1",
                "category_id": "c1",
                "name": "Frango grelhado",
                "description": "Com arroz e feijão",
                "price": 22,
                "promotional_price": None,
                "image_url": "https://img.example/p1.webp",
                "sort_order": 0,
            },
            {
                "id": "p2",
                "category_id": "c2",
                "name": "Refrigerante lata",
                "description": None,
                "price": 7.5,
                "promotional_price": 5,
                "image_url": None,
                "sort_order": 0,
            },
        ],
    }


def test_link_do_kicardapio() -> None:
    assert kicardapio.parse_menu_url("https://kicardapio.com.br/toca-do-sabor") == "toca-do-sabor"
    assert kicardapio.parse_menu_url("kicardapio.com.br/toca-do-sabor") == "toca-do-sabor"
    for invalid in ("https://example.com/toca", "https://kicardapio.com.br/", "https://kicardapio.com.br/a/b"):
        try:
            kicardapio.parse_menu_url(invalid)
        except kicardapio.CatalogImportError:
            continue
        raise AssertionError(f"deveria recusar {invalid}")


def test_descobre_api_no_html() -> None:
    html = '... "https://abcdefghijkl.supabase.co" ... sb_publishable_abc123XYZ_- ...'
    base, key = kicardapio.discover(html)
    assert base == "https://abcdefghijkl.supabase.co"
    assert key == "sb_publishable_abc123XYZ_-"


def test_preview_resume() -> None:
    data = kicardapio.preview(payload())
    assert data["restaurant"]["name"] == "Toca do sabor"
    assert data["counts"] == {"categories": 2, "items": 2}
    assert data["sample"][1]["price_cents"] == 500
    assert data["categories"][1] == {"name": "Bebidas", "count": 1}


def test_importar_mesclando() -> None:
    conn = make_test_db()
    result = kicardapio.import_menu(conn, payload(), "merge")
    assert result["categories_created"] == 2
    assert result["items_created"] == 2

    categories = {row["name"]: row for row in conn.execute("SELECT * FROM categories")}
    assert set(categories) == {"Pratos", "Bebidas"}
    items = {row["name"]: row for row in conn.execute("SELECT * FROM items")}
    assert items["Frango grelhado"]["price_cents"] == 2200
    assert items["Refrigerante lata"]["price_cents"] == 500
    assert items["Frango grelhado"]["station_id"] == "st_cozinha"
    assert items["Refrigerante lata"]["station_id"] == "st_bar"
    assert items["Frango grelhado"]["image_url"].endswith("p1.webp")

    again = kicardapio.import_menu(conn, payload(), "merge")
    assert again["categories_created"] == 0
    assert again["items_created"] == 0
    assert again["items_updated"] == 2
    conn.close()


def test_importar_substituindo() -> None:
    conn = make_test_db()
    kicardapio.import_menu(conn, payload(), "merge")
    other = payload("Outro restaurante")
    other["categories"] = [{"id": "c9", "name": "Massas", "sort_order": 0}]
    other["products"] = [
        {"id": "p9", "category_id": "c9", "name": "Lasanha", "description": None, "price": 39, "promotional_price": None, "image_url": None, "sort_order": 0}
    ]
    result = kicardapio.import_menu(conn, other, "replace")
    assert result["categories_created"] == 1
    assert result["items_created"] == 1
    names = [row["name"] for row in conn.execute("SELECT name FROM items")]
    assert names == ["Lasanha"]
    assert conn.execute("SELECT COUNT(*) AS n FROM categories").fetchone()["n"] == 1
    conn.close()


def test_importar_duplicando() -> None:
    conn = make_test_db()
    kicardapio.import_menu(conn, payload(), "merge")
    result = kicardapio.import_menu(conn, payload(), "duplicate")
    assert result["categories_created"] == 2
    assert result["items_created"] == 2
    names = [row["name"] for row in conn.execute("SELECT name FROM categories ORDER BY sort, name")]
    assert "Pratos · Toca do sabor" in names
    assert conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()["n"] == 4
    duplicate = conn.execute(
        "SELECT * FROM items WHERE external_id IS NULL LIMIT 1"
    ).fetchone()
    assert duplicate is not None
    conn.close()
