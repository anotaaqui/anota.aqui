"""Cadastro assistido de cardápio.

A LLM só propõe operações. Este módulo valida no banco, aceita imagens por URL
ou upload e grava em lote somente depois da confirmação do atendente.
"""

from __future__ import annotations

import base64
import io
import os
import re
import sqlite3
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Any

from ..db import transaction
from ..ids import uuid7

BASE = Path(os.environ.get("LOCALAPPDATA", ".")) / "anota.aqui"
IMAGES = BASE / "menu-images"
MAX_IMAGE_BYTES = 8 * 1024 * 1024


class MenuAssistantError(RuntimeError):
    pass


def _now() -> int:
    return int(time.time() * 1000)


def _text(value: Any, limit: int = 120) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())[:limit]


def _price_cents(value: Any, cents: Any = None) -> int | None:
    if isinstance(cents, int) and 0 <= cents <= 10_000_000:
        return cents
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return max(0, min(10_000_000, int(round(float(value) * 100))))
    text = str(value).replace("R$", "").replace("r$", "").strip()
    if not text:
        return None
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return max(0, min(10_000_000, int(round(float(text) * 100))))
    except ValueError:
        return None


def _slug(conn: sqlite3.Connection, name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "-", normalized).strip("-") or "categoria"
    slug = base
    index = 2
    while conn.execute("SELECT 1 FROM categories WHERE slug = ?", (slug,)).fetchone():
        slug = f"{base}-{index}"
        index += 1
    return slug


def _image_url(value: Any) -> str | None:
    url = _text(value, 500)
    if not url:
        return None
    if url.startswith(("http://", "https://")):
        return url
    if url.startswith("/api/menu/image/"):
        return url
    return None


def _image_path(value: Any) -> str | None:
    path = str(value or "").strip()
    if not path:
        return None
    candidate = Path(path)
    try:
        candidate.resolve().relative_to(IMAGES.resolve())
    except (ValueError, OSError):
        return None
    return str(candidate) if candidate.exists() else None


def save_image(data: str, filename: str = "imagem") -> dict[str, Any]:
    raw = (data or "").strip()
    if raw.startswith("data:"):
        raw = raw.split(",", 1)[-1]
    try:
        payload = base64.b64decode(raw, validate=True)
    except (ValueError, TypeError) as error:
        raise MenuAssistantError("imagem inválida") from error
    if not payload:
        raise MenuAssistantError("imagem vazia")
    if len(payload) > MAX_IMAGE_BYTES:
        raise MenuAssistantError("imagem maior que 8 MB")
    try:
        from PIL import Image
    except ImportError as error:  # pragma: no cover
        raise MenuAssistantError("Pillow não instalado") from error
    try:
        image = Image.open(io.BytesIO(payload)).convert("RGB")
    except Exception as error:  # noqa: BLE001
        raise MenuAssistantError("arquivo não é uma imagem válida") from error

    if max(image.size) > 1600:
        image.thumbnail((1600, 1600), Image.LANCZOS)
    IMAGES.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.png"
    path = IMAGES / name
    image.save(path, "PNG", optimize=True)
    return {
        "name": name,
        "path": str(path),
        "url": f"/api/menu/image/{name}",
        "width": image.width,
        "height": image.height,
    }


def validate(conn: sqlite3.Connection, operations: Any) -> dict[str, Any]:
    if not isinstance(operations, list):
        raise MenuAssistantError("operações inválidas")
    cleaned: list[dict[str, Any]] = []
    missing: list[str] = []
    seen: set[tuple[str, str, str]] = set()

    for raw in operations[:40]:
        if not isinstance(raw, dict):
            continue
        kind = str(raw.get("kind") or "").strip().lower()
        name = _text(raw.get("name"), 100)
        if kind not in ("category", "item"):
            continue
        if not name:
            missing.append("nome de uma categoria/item")
            continue
        if kind == "category":
            key = ("category", "", name.lower())
            if key in seen:
                continue
            seen.add(key)
            cleaned.append({"kind": "category", "name": name})
            continue

        category = _text(raw.get("category"), 100)
        if not category:
            missing.append(f"categoria do item {name}")
            continue
        price = _price_cents(raw.get("price"), raw.get("price_cents"))
        if price is None:
            missing.append(f"preço do item {name}")
        image_url = _image_url(raw.get("image_url"))
        image_path = _image_path(raw.get("image_path"))
        if image_path and not image_url:
            image_url = f"/api/menu/image/{Path(image_path).name}"
        key = ("item", category.lower(), name.lower())
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(
            {
                "kind": "item",
                "category": category,
                "name": name,
                "price_cents": price,
                "description": _text(raw.get("description"), 300) or None,
                "image_url": image_url,
                "image_path": image_path,
                "station": _text(raw.get("station"), 60) or None,
            }
        )

    return {"operations": cleaned, "missing": missing}


def commit(conn: sqlite3.Connection, operations: Any) -> dict[str, Any]:
    validated = validate(conn, operations)
    cleaned = validated["operations"]
    if not cleaned:
        raise MenuAssistantError("nenhuma operação válida")
    pending = [item for item in cleaned if item["kind"] == "item" and item.get("price_cents") is None]
    if pending:
        names = ", ".join(item["name"] for item in pending[:5])
        raise MenuAssistantError(f"informe o preço de: {names}")

    now = _now()
    stats = {
        "categories_created": 0,
        "categories_updated": 0,
        "items_created": 0,
        "items_updated": 0,
    }
    with transaction(conn):
        category_ids: dict[str, str] = {}
        for operation in cleaned:
            if operation["kind"] != "category":
                continue
            row = conn.execute(
                "SELECT id FROM categories WHERE name = ? COLLATE NOCASE", (operation["name"],)
            ).fetchone()
            if row is not None:
                category_ids[operation["name"].lower()] = row["id"]
                continue
            category_id = uuid7(now)
            sort = conn.execute("SELECT COALESCE(MAX(sort), 0) + 1 AS next FROM categories").fetchone()["next"]
            conn.execute(
                """INSERT INTO categories
                   (id, name, slug, sort, active, created_at, updated_at, source, external_id)
                   VALUES (?, ?, ?, ?, 1, ?, ?, 'assistant', NULL)""",
                (category_id, operation["name"], _slug(conn, operation["name"]), sort, now, now),
            )
            category_ids[operation["name"].lower()] = category_id
            stats["categories_created"] += 1

        for operation in cleaned:
            if operation["kind"] != "item":
                continue
            category_key = operation["category"].lower()
            category_id = category_ids.get(category_key)
            if category_id is None:
                row = conn.execute(
                    "SELECT id FROM categories WHERE name = ? COLLATE NOCASE", (operation["category"],)
                ).fetchone()
                if row is None:
                    raise MenuAssistantError(f"categoria não encontrada: {operation['category']}")
                category_id = row["id"]
                category_ids[category_key] = category_id

            existing = conn.execute(
                """SELECT id FROM items
                   WHERE category_id = ? AND name = ? COLLATE NOCASE""",
                (category_id, operation["name"]),
            ).fetchone()
            station_id = None
            if operation.get("station"):
                station = conn.execute(
                    "SELECT id FROM stations WHERE name = ? COLLATE NOCASE OR slug = ? COLLATE NOCASE",
                    (operation["station"], operation["station"]),
                ).fetchone()
                station_id = station["id"] if station else None

            if existing is not None:
                conn.execute(
                    """UPDATE items SET price_cents = ?, description = COALESCE(?, description),
                              image_url = COALESCE(?, image_url), image_path = COALESCE(?, image_path),
                              station_id = COALESCE(?, station_id), active = 1, updated_at = ?
                       WHERE id = ?""",
                    (
                        operation["price_cents"],
                        operation.get("description"),
                        operation.get("image_url"),
                        operation.get("image_path"),
                        station_id,
                        now,
                        existing["id"],
                    ),
                )
                stats["items_updated"] += 1
            else:
                sort = conn.execute(
                    "SELECT COALESCE(MAX(sort), 0) + 1 AS next FROM items WHERE category_id = ?",
                    (category_id,),
                ).fetchone()["next"]
                conn.execute(
                    """INSERT INTO items
                       (id, category_id, name, description, price_cents, station_id, active, sort,
                        image_path, created_at, updated_at, source, external_id, image_url)
                       VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, 'assistant', NULL, ?)""",
                    (
                        uuid7(now),
                        category_id,
                        operation["name"],
                        operation.get("description"),
                        operation["price_cents"],
                        station_id,
                        sort,
                        operation.get("image_path"),
                        now,
                        now,
                        operation.get("image_url"),
                    ),
                )
                stats["items_created"] += 1

    return {**stats, "missing": validated["missing"]}
