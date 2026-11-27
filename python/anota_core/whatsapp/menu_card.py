"""Gera o cardápio em imagem para anexar no WhatsApp.

O desenho usa os itens do banco (nome, descrição, preço e foto). As imagens são
baixadas e cacheadas; falha de rede cai para um marcador com a inicial.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sqlite3
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from ..catalog import context as catalog_context

WIDTH = 1080
MARGIN = 48
GAP = 24
CARD_W = (WIDTH - 2 * MARGIN - GAP) // 2
CARD_H = 176
HEADER_H = 190
FOOTER_H = 96

CREAM = (255, 248, 236)
INK = (43, 33, 24)
MUTED = (122, 106, 90)
TERRACOTTA = (180, 85, 45)
LINE = (232, 220, 200)
WHITE = (255, 255, 255)
SOFT = (250, 243, 231)

BASE = Path(os.environ.get("LOCALAPPDATA", ".")) / "anota.aqui"
CARDS = BASE / "menu-cards"
CACHE = BASE / "menu-cache"
FONTS = Path("C:/Windows/Fonts")


class MenuCardError(RuntimeError):
    pass


def generate(conn: sqlite3.Connection, item_ids: list[str] | None = None) -> dict[str, Any]:
    items = _items(conn, item_ids)
    if not items:
        raise MenuCardError("nenhum item ativo para gerar o cardápio")

    signature = json.dumps(
        {
            "store": _store_name(conn),
            "items": [
                (item["id"], item["name"], item["price_cents"], item.get("image_url"))
                for item in items
            ],
        },
        ensure_ascii=False,
    )
    digest = hashlib.sha1(signature.encode("utf-8")).hexdigest()[:14]
    CARDS.mkdir(parents=True, exist_ok=True)
    path = CARDS / f"card-{digest}.png"
    if not path.exists():
        _draw(conn, items, path)

    return {
        "name": path.name,
        "path": str(path),
        "url": f"/api/whatsapp/menu-card/{path.name}",
        "items": len(items),
    }


def _items(conn: sqlite3.Connection, item_ids: list[str] | None) -> list[dict[str, Any]]:
    if item_ids:
        rows = catalog_context.items_by_ids(conn, item_ids)
        return [dict(row) for row in rows if row.get("active")]
    rows = conn.execute(
        """SELECT i.id, i.name, i.price_cents, i.description, i.image_url, i.image_path, i.active,
                  i.station_id, c.name AS category, c.sort AS category_sort, i.sort AS item_sort
           FROM items i JOIN categories c ON c.id = i.category_id
           WHERE i.active = 1
           ORDER BY c.sort, i.sort, i.name"""
    ).fetchall()
    return [dict(row) for row in rows]


def _draw(conn: sqlite3.Connection, items: list[dict[str, Any]], path: Path) -> None:
    grouped_map: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        category = item.get("category") or "Cardápio"
        grouped_map.setdefault(category, []).append(item)
    grouped = list(grouped_map.items())

    height = HEADER_H + FOOTER_H
    for _, category_items in grouped:
        rows = (len(category_items) + 1) // 2
        height += 64 + rows * (CARD_H + 12)

    canvas = Image.new("RGB", (WIDTH, height), CREAM)
    draw = ImageDraw.Draw(canvas)
    _header(draw, conn)

    y = HEADER_H
    for category, category_items in grouped:
        draw.text((MARGIN, y), category.upper(), font=_font("segoeuib.ttf", 26), fill=TERRACOTTA)
        draw.line((MARGIN, y + 42, WIDTH - MARGIN, y + 42), fill=LINE, width=2)
        y += 64
        for index, item in enumerate(category_items):
            column = index % 2
            row = index // 2
            _item_card(
                draw,
                item,
                MARGIN + column * (CARD_W + GAP),
                y + row * (CARD_H + 12),
            )
        y += ((len(category_items) + 1) // 2) * (CARD_H + 12)

    _footer(draw, height)
    canvas.save(path, "PNG", optimize=True)


def _header(draw: ImageDraw.ImageDraw, conn: sqlite3.Connection) -> None:
    draw.text((MARGIN, 42), "CARDÁPIO", font=_font("segoeuib.ttf", 20), fill=TERRACOTTA)
    title = _store_name(conn)
    draw.text((MARGIN, 76), title, font=_font("georgiab.ttf", 54), fill=INK)
    draw.text(
        (MARGIN, 144),
        "Itens, descrições e preços do cardápio cadastrado.",
        font=_font("segoeui.ttf", 20),
        fill=MUTED,
    )
    draw.line((MARGIN, HEADER_H - 18, WIDTH - MARGIN, HEADER_H - 18), fill=LINE, width=2)


def _footer(draw: ImageDraw.ImageDraw, height: int) -> None:
    draw.line((MARGIN, height - 70, WIDTH - MARGIN, height - 70), fill=LINE, width=2)
    draw.text(
        (MARGIN, height - 52),
        "anota.aqui · operação local",
        font=_font("segoeuib.ttf", 18),
        fill=TERRACOTTA,
    )
    draw.text(
        (WIDTH - 430, height - 52),
        "Peça pelo WhatsApp",
        font=_font("segoeui.ttf", 18),
        fill=MUTED,
    )


def _item_card(draw: ImageDraw.ImageDraw, item: dict[str, Any], x: int, y: int) -> None:
    draw.rounded_rectangle((x, y, x + CARD_W, y + CARD_H), radius=16, fill=SOFT, outline=LINE, width=1)
    thumb = _thumb(item.get("image_url"), item.get("image_path"))
    if thumb is not None:
        mask = Image.new("L", (128, 128), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, 128, 128), radius=14, fill=255)
        draw._image.paste(thumb, (x + 16, y + 24), mask)
    else:
        draw.rounded_rectangle((x + 16, y + 24, x + 144, y + 152), radius=14, fill=LINE)
        initial = (item.get("name") or "?").strip()[:1].upper()
        draw.text((x + 66, y + 66), initial, font=_font("segoeuib.ttf", 42), fill=MUTED)

    text_x = x + 160
    text_w = CARD_W - 176
    name_lines = _wrap(draw, item.get("name") or "", _font("segoeuib.ttf", 23), text_w, 2)
    name_y = y + 22
    for line in name_lines:
        draw.text((text_x, name_y), line, font=_font("segoeuib.ttf", 23), fill=INK)
        name_y += 28

    description = (item.get("description") or "").strip()
    if description:
        desc_lines = _wrap(draw, description, _font("segoeui.ttf", 15), text_w, 2)
        desc_y = name_y + 2
        for line in desc_lines:
            draw.text((text_x, desc_y), line, font=_font("segoeui.ttf", 15), fill=MUTED)
            desc_y += 20

    price = f"R$ {item['price_cents'] / 100:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    draw.text((text_x, y + CARD_H - 40), price, font=_font("segoeuib.ttf", 21), fill=TERRACOTTA)


def _thumb(url: str | None, path: str | None = None) -> Image.Image | None:
    if path:
        local = Path(path)
        if local.is_file():
            try:
                return Image.open(local).convert("RGB")
            except OSError:
                pass
    if not url:
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha1(url.encode("utf-8")).hexdigest()[:20] + ".png"
    path = CACHE / name
    if path.exists():
        try:
            return Image.open(path).convert("RGB")
        except OSError:
            path.unlink(missing_ok=True)
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "anota.aqui/0.1"})
        with urllib.request.urlopen(request, timeout=6) as response:
            data = response.read(4_000_000)
        image = Image.open(io.BytesIO(data)).convert("RGB")
    except Exception:  # noqa: BLE001
        return None
    side = min(image.size)
    left = (image.width - side) // 2
    top = (image.height - side) // 2
    image = image.crop((left, top, left + side, top + side)).resize((128, 128), Image.LANCZOS)
    image.save(path, "PNG")
    return image


def _wrap(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
    max_lines: int,
) -> list[str]:
    words = re.sub(r"\s+", " ", text).strip().split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textlength(candidate, font=font) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
        current = word
        if len(lines) >= max_lines:
            break
    if current and len(lines) < max_lines:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    if lines and len(lines) == max_lines and len(" ".join(words)) > len(" ".join(lines)):
        lines[-1] = lines[-1].rstrip(" .") + "…"
    return lines


def _store_name(conn: sqlite3.Connection) -> str:
    try:
        row = conn.execute("SELECT name FROM store LIMIT 1").fetchone()
        if row and row["name"]:
            return str(row["name"])
    except sqlite3.Error:
        pass
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = 'store.name'").fetchone()
        if row and row["value"]:
            return str(row["value"])
    except sqlite3.Error:
        pass
    return "Cardápio"


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    candidates = [FONTS / name, FONTS / "arial.ttf", FONTS / "segoeui.ttf"]
    for candidate in candidates:
        if candidate.exists():
            try:
                return ImageFont.truetype(str(candidate), size)
            except OSError:
                continue
    return ImageFont.load_default(size)
