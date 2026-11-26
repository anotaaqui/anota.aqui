"""Importação de cardápio público do KiCardápio.

O KiCardápio é um SPA; o cardápio vem da API pública do Supabase usado pela
própria página. Descobrimos a URL do projeto e a chave publishable no HTML,
sem embutir credenciais de terceiros no código.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from ..db import transaction
from ..ids import uuid7

ALLOWED_HOSTS = {"kicardapio.com.br", "www.kicardapio.com.br"}
MAX_BYTES = 3 * 1024 * 1024
MAX_ITEMS = 500
BAR_HINTS = ("bebida", "cerveja", "energ", "suco", "refrigerante", "agua", "vinho", "drink", "cafe")
MODES = ("merge", "replace", "duplicate")


class CatalogImportError(ValueError):
    pass


def _now() -> int:
    return int(time.time() * 1000)


def normalize(text: str | None) -> str:
    value = unicodedata.normalize("NFKD", text or "")
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", value.lower()).strip()


def slugify(text: str | None) -> str:
    value = normalize(text)
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value[:60] or "categoria"


def parse_menu_url(url: str) -> str:
    value = (url or "").strip()
    if not value:
        raise CatalogImportError("informe o link do cardápio")
    if "://" not in value:
        value = "https://" + value
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in ("http", "https"):
        raise CatalogImportError("link inválido")
    if (parsed.netloc or "").lower() not in ALLOWED_HOSTS:
        raise CatalogImportError("use um link do kicardapio.com.br")
    slug = (parsed.path or "").strip("/").split("/")[0]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,79}", slug):
        raise CatalogImportError("link sem o nome do restaurante")
    return slug


def _http(url: str, headers: dict[str, str] | None = None, timeout: int = 20) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "anota.aqui/0.2 (+catalog-import)",
            "Accept": "text/html,application/json",
            **(headers or {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        raise CatalogImportError(f"o cardápio respondeu {error.code}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise CatalogImportError("não foi possível acessar o cardápio") from error
    if len(data) > MAX_BYTES:
        raise CatalogImportError("cardápio grande demais")
    return data


def discover(html: str) -> tuple[str, str]:
    host = re.search(r"https://([a-z0-9]+)\.supabase\.co", html)
    key = re.search(r"sb_publishable_[A-Za-z0-9_\-]{10,}", html)
    if not host or not key:
        raise CatalogImportError("não encontrei a API pública deste cardápio")
    return f"https://{host.group(1)}.supabase.co", key.group(0)


def _supabase_get(base: str, key: str, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
    query = urllib.parse.urlencode(params)
    url = f"{base}/rest/v1/{path}?{query}"
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
    }
    raw = _http(url, headers=headers)
    try:
        data = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as error:
        raise CatalogImportError("resposta inválida da API do cardápio") from error
    if isinstance(data, dict):
        message = data.get("message") or data.get("error")
        if message:
            raise CatalogImportError(str(message))
        return []
    if not isinstance(data, list):
        raise CatalogImportError("resposta inesperada da API do cardápio")
    return data


def fetch_menu(url: str) -> dict[str, Any]:
    slug = parse_menu_url(url)
    page = _http(f"https://kicardapio.com.br/{slug}").decode("utf-8", "replace")
    base, key = discover(page)

    establishments = _supabase_get(
        base,
        key,
        "establishments",
        {
            "select": "id,name,slug,description,logo_url,minimum_order,average_prep_time",
            "slug": f"eq.{slug}",
        },
    )
    if not establishments:
        raise CatalogImportError("restaurante não encontrado no KiCardápio")
    restaurant = establishments[0]

    categories = _supabase_get(
        base,
        key,
        "categories",
        {
            "select": "id,name,description,sort_order",
            "establishment_id": f"eq.{restaurant['id']}",
            "is_active": "eq.true",
            "is_internal": "eq.false",
            "is_visible_public": "eq.true",
            "order": "sort_order.asc",
        },
    )

    products = _supabase_get(
        base,
        key,
        "products",
        {
            "select": "id,category_id,name,description,price,promotional_price,image_url,sort_order,is_available",
            "establishment_id": f"eq.{restaurant['id']}",
            "is_available": "eq.true",
            "is_deleted": "eq.false",
            "order": "sort_order.asc",
        },
    )
    if len(products) > MAX_ITEMS:
        products = products[:MAX_ITEMS]

    return {
        "restaurant": restaurant,
        "categories": categories,
        "products": products,
        "source": "kicardapio",
    }


def _cents(value: Any) -> int:
    try:
        return int(round(float(value) * 100))
    except (TypeError, ValueError):
        return 0


def _effective_price(product: dict[str, Any]) -> int:
    price = _cents(product.get("price"))
    promo = _cents(product.get("promotional_price"))
    if promo > 0 and (price == 0 or promo < price):
        return promo
    return price


def _unique_category_slug(conn: sqlite3.Connection, base: str) -> str:
    slug = base
    index = 2
    while conn.execute("SELECT 1 FROM categories WHERE slug = ?", (slug,)).fetchone():
        slug = f"{base}-{index}"
        index += 1
    return slug


def _ensure_stations(conn: sqlite3.Connection) -> None:
    now = _now()
    for station_id, name, slug, kind in (
        ("st_cozinha", "Cozinha", "cozinha", "kitchen"),
        ("st_bar", "Bar", "bar", "bar"),
    ):
        existing = conn.execute("SELECT 1 FROM stations WHERE id = ?", (station_id,)).fetchone()
        if existing:
            continue
        conn.execute(
            """INSERT INTO stations (id, name, slug, kind, active, sort, created_at, updated_at)
               VALUES (?, ?, ?, ?, 1, 0, ?, ?)""",
            (station_id, name, slug, kind, now, now),
        )


def _station_for(category_name: str) -> str:
    text = normalize(category_name)
    return "st_bar" if any(hint in text for hint in BAR_HINTS) else "st_cozinha"


def preview(payload: dict[str, Any]) -> dict[str, Any]:
    restaurant = payload.get("restaurant") or {}
    categories = payload.get("categories") or []
    products = payload.get("products") or []
    by_category: dict[str, int] = {}
    for product in products:
        key = str(product.get("category_id") or "")
        by_category[key] = by_category.get(key, 0) + 1

    categories = [category for category in categories if by_category.get(str(category.get("id")))]

    sample = []
    for product in products[:6]:
        price = _effective_price(product)
        sample.append(
            {
                "name": product.get("name"),
                "price_cents": price,
                "image_url": product.get("image_url"),
                "category": next(
                    (item.get("name") for item in categories if item.get("id") == product.get("category_id")),
                    None,
                ),
            }
        )

    return {
        "restaurant": {
            "name": (restaurant.get("name") or "").strip(),
            "slug": restaurant.get("slug"),
            "description": restaurant.get("description"),
            "logo_url": restaurant.get("logo_url"),
            "minimum_order_cents": _cents(restaurant.get("minimum_order")),
            "average_prep_time": restaurant.get("average_prep_time"),
        },
        "categories": [
            {
                "name": (category.get("name") or "").strip(),
                "count": by_category.get(str(category.get("id")), 0),
            }
            for category in categories
        ],
        "counts": {"categories": len(categories), "items": len(products)},
        "sample": sample,
        "limitations": "Adicionais e opções ficam de fora nesta versão.",
    }


def import_menu(conn: sqlite3.Connection, payload: dict[str, Any], mode: str = "merge") -> dict[str, Any]:
    if mode not in MODES:
        raise CatalogImportError("modo inválido")
    restaurant = payload.get("restaurant") or {}
    source_categories = payload.get("categories") or []
    products = payload.get("products") or []
    used_categories = {str(product.get("category_id") or "") for product in products}
    source_categories = [
        category for category in source_categories if str(category.get("id")) in used_categories
    ]
    if not source_categories or not products:
        raise CatalogImportError("este cardápio não tem categorias ou itens visíveis")

    name = (restaurant.get("name") or "Restaurante").strip()
    short = name[:40]
    now = _now()
    stats = {
        "mode": mode,
        "restaurant": name,
        "categories_created": 0,
        "categories_updated": 0,
        "items_created": 0,
        "items_updated": 0,
        "items_skipped": 0,
    }

    with transaction(conn):
        _ensure_stations(conn)

        if mode == "replace":
            conn.execute("UPDATE order_items SET item_id = NULL WHERE item_id IS NOT NULL")
            conn.execute("DELETE FROM availability WHERE subject_type IN ('item', 'category')")
            conn.execute("DELETE FROM items")
            conn.execute("DELETE FROM categories")

        local_categories: dict[str, str] = {}
        used_names: set[str] = set()
        for index, category in enumerate(source_categories):
            source_id = str(category.get("id") or "")
            category_name = (category.get("name") or "").strip() or "Outros"
            external = None if mode == "duplicate" else source_id
            existing = None
            if external:
                existing = conn.execute(
                    "SELECT * FROM categories WHERE source = 'kicardapio' AND external_id = ?",
                    (external,),
                ).fetchone()
            if existing is None and mode != "duplicate":
                existing = conn.execute(
                    "SELECT * FROM categories WHERE slug = ?", (f"cat_{slugify(category_name)}",)
                ).fetchone()

            if existing is not None:
                conn.execute(
                    "UPDATE categories SET name = ?, sort = ?, source = 'kicardapio', external_id = ?, updated_at = ? WHERE id = ?",
                    (category_name, index, external, now, existing["id"]),
                )
                local_categories[source_id] = existing["id"]
                stats["categories_updated"] += 1
                continue

            display_name = category_name
            if mode == "duplicate":
                display_name = f"{category_name} · {short}"
                suffix = 2
                while display_name in used_names:
                    display_name = f"{category_name} · {short} ({suffix})"
                    suffix += 1
                used_names.add(display_name)
            slug_base = f"cat_{slugify(category_name)}"
            slug = _unique_category_slug(conn, slug_base)
            category_id = f"cat_{uuid7(now)}"
            conn.execute(
                """INSERT INTO categories
                   (id, name, slug, sort, active, source, external_id, created_at, updated_at)
                   VALUES (?, ?, ?, ?, 1, 'kicardapio', ?, ?, ?)""",
                (category_id, display_name, slug, index, external, now, now),
            )
            local_categories[source_id] = category_id
            stats["categories_created"] += 1

        fallback_category = next(iter(local_categories.values()), None)
        for index, product in enumerate(products):
            item_name = (product.get("name") or "").strip()
            price = _effective_price(product)
            if not item_name or price <= 0:
                stats["items_skipped"] += 1
                continue
            source_category = str(product.get("category_id") or "")
            category_id = local_categories.get(source_category) or fallback_category
            if not category_id:
                stats["items_skipped"] += 1
                continue
            external = None if mode == "duplicate" else str(product.get("id") or "") or None
            existing = None
            if external:
                existing = conn.execute(
                    "SELECT * FROM items WHERE source = 'kicardapio' AND external_id = ?",
                    (external,),
                ).fetchone()
            if existing is None and mode == "merge":
                existing = conn.execute(
                    """SELECT * FROM items
                       WHERE category_id = ? AND lower(trim(name)) = lower(trim(?))
                       LIMIT 1""",
                    (category_id, item_name),
                ).fetchone()

            station = _station_for(
                next(
                    (
                        category.get("name") or ""
                        for category in source_categories
                        if str(category.get("id")) == source_category
                    ),
                    "",
                )
            )
            description = (product.get("description") or "").strip() or None
            image_url = product.get("image_url") or None
            sort = int(product.get("sort_order") or index)

            if existing is not None:
                conn.execute(
                    """UPDATE items SET category_id = ?, name = ?, description = ?, price_cents = ?,
                         station_id = ?, active = 1, sort = ?, image_url = ?,
                         source = 'kicardapio', external_id = ?, updated_at = ?
                       WHERE id = ?""",
                    (
                        category_id,
                        item_name,
                        description,
                        price,
                        station,
                        sort,
                        image_url,
                        external,
                        now,
                        existing["id"],
                    ),
                )
                stats["items_updated"] += 1
                continue

            conn.execute(
                """INSERT INTO items
                   (id, category_id, name, description, price_cents, station_id, active, sort,
                    image_path, image_url, source, external_id, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, 1, ?, NULL, ?, 'kicardapio', ?, ?, ?)""",
                (
                    uuid7(now),
                    category_id,
                    item_name,
                    description,
                    price,
                    station,
                    sort,
                    image_url,
                    external,
                    now,
                    now,
                ),
            )
            stats["items_created"] += 1

    conn.execute(
        """INSERT INTO settings (key, value, updated_at) VALUES ('store.name', ?, ?)
           ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at""",
        (name, now),
    )
    return stats
