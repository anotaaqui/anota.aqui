import base64
import io
from pathlib import Path

import pytest
from PIL import Image

from anota_core.catalog import assistant
from anota_core.db import make_test_db


def test_valida_preco_e_campos() -> None:
    conn = make_test_db()
    result = assistant.validate(
        conn,
        [
            {"kind": "category", "name": "Bebidas"},
            {"kind": "item", "category": "Bebidas", "name": "Suco", "price": "R$ 8,00"},
            {"kind": "item", "category": "Bebidas", "name": "Agua"},
        ],
    )
    assert result["operations"][0]["name"] == "Bebidas"
    assert result["operations"][1]["price_cents"] == 800
    assert any("Agua" in item for item in result["missing"])
    conn.close()


def test_commit_cria_categoria_e_varios_itens() -> None:
    conn = make_test_db()
    stats = assistant.commit(
        conn,
        [
            {"kind": "category", "name": "Bebidas"},
            {"kind": "item", "category": "Bebidas", "name": "Suco", "price": "8,00"},
            {"kind": "item", "category": "Bebidas", "name": "Agua", "price": "3,00"},
        ],
    )
    assert stats["categories_created"] == 1
    assert stats["items_created"] == 2
    rows = conn.execute(
        "SELECT name, price_cents FROM items ORDER BY name"
    ).fetchall()
    assert [(row["name"], row["price_cents"]) for row in rows] == [("Agua", 300), ("Suco", 800)]
    conn.close()


def test_commit_recusa_item_sem_preco() -> None:
    conn = make_test_db()
    with pytest.raises(assistant.MenuAssistantError):
        assistant.commit(
            conn,
            [{"kind": "item", "category": "Bebidas", "name": "Suco"}],
        )
    conn.close()


def test_upload_de_imagem() -> None:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), (196, 68, 42)).save(buffer, "PNG")
    result = assistant.save_image(base64.b64encode(buffer.getvalue()).decode(), "suco.png")
    path = Path(result["path"])
    assert path.exists()
    assert result["url"].startswith("/api/menu/image/")
    path.unlink(missing_ok=True)
