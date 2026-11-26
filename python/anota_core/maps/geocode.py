"""Geocodificação com Nominatim/OpenStreetMap.

Consulta forward (endereço -> lat/lng) e reverse (lat/lng -> endereço).
Sem cache persistente; os resultados ficam no próprio endereço do pedido.
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from typing import Any

NOMINATIM_URL = os.environ.get(
    "ANOTA_NOMINATIM_URL", "https://nominatim.openstreetmap.org"
).rstrip("/")
USER_AGENT = os.environ.get(
    "ANOTA_NOMINATIM_USER_AGENT", "anota.aqui/1.0 (zionfmbrasil@gmail.com)"
)
_CACHE: dict[str, dict[str, Any]] = {}


def _request(path: str, params: dict[str, Any]) -> dict[str, Any] | None:
    query = urllib.parse.urlencode(params)
    request = urllib.request.Request(
        f"{NOMINATIM_URL}{path}?{query}",
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Accept-Language": "pt-BR",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _normalize(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if not data:
        return None
    try:
        lat = float(data.get("lat"))
        lng = float(data.get("lon"))
    except (TypeError, ValueError):
        return None
    details = data.get("address") or {}
    street = (
        details.get("road")
        or details.get("pedestrian")
        or details.get("footway")
        or details.get("path")
        or details.get("residential")
    )
    return {
        "lat": lat,
        "lng": lng,
        "display_name": data.get("display_name"),
        "street": street,
        "number": details.get("house_number"),
        "district": details.get("suburb")
        or details.get("neighbourhood")
        or details.get("city_district"),
        "city": details.get("city")
        or details.get("town")
        or details.get("village")
        or details.get("municipality"),
        "state": details.get("state_code") or details.get("state"),
        "postal_code": details.get("postcode"),
    }


def format_query(address: dict[str, Any]) -> str:
    parts = [
        address.get("street"),
        address.get("number"),
        address.get("complement"),
        address.get("district"),
        address.get("city"),
        address.get("state"),
        address.get("postal_code"),
        "Brasil",
    ]
    return ", ".join(str(part).strip() for part in parts if str(part or "").strip())


def forward(address: dict[str, Any] | str) -> dict[str, Any] | None:
    query = address if isinstance(address, str) else format_query(address)
    query = " ".join(str(query or "").split())
    if not query:
        return None
    cached = _CACHE.get(f"f:{query}")
    if cached is not None:
        return cached
    data = _request(
        "/search",
        {
            "q": query,
            "format": "jsonv2",
            "limit": 1,
            "addressdetails": 1,
            "countrycodes": "br",
        },
    )
    if not isinstance(data, list) or not data:
        return None
    result = _normalize(data[0])
    if result is not None:
        _CACHE[f"f:{query}"] = result
    return result


def reverse(lat: float, lng: float) -> dict[str, Any] | None:
    try:
        lat_value = float(lat)
        lng_value = float(lng)
    except (TypeError, ValueError):
        return None
    key = f"r:{lat_value:.6f},{lng_value:.6f}"
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    data = _request(
        "/reverse",
        {
            "lat": f"{lat_value:.7f}",
            "lon": f"{lng_value:.7f}",
            "format": "jsonv2",
            "addressdetails": 1,
            "zoom": 18,
        },
    )
    if not isinstance(data, dict):
        return None
    result = _normalize(data)
    if result is not None:
        _CACHE[key] = result
    return result


def geocode_missing(
    conn, limit: int = 12
) -> dict[str, int]:
    """Geocodifica endereços sem coordenadas, respeitando o limite do Nominatim."""
    rows = conn.execute(
        """SELECT * FROM addresses
           WHERE (lat IS NULL OR lng IS NULL) AND street IS NOT NULL AND street <> ''
           ORDER BY updated_at DESC LIMIT ?""",
        (max(1, min(limit, 30)),),
    ).fetchall()
    updated = 0
    for row in rows:
        result = forward(dict(row))
        if result is None:
            time.sleep(1.05)
            continue
        conn.execute(
            """UPDATE addresses SET lat = ?, lng = ?, updated_at = ? WHERE id = ?""",
            (result["lat"], result["lng"], int(time.time() * 1000), row["id"]),
        )
        updated += 1
        time.sleep(1.05)
    return {"checked": len(rows), "updated": updated}
