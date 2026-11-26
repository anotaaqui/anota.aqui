"""KPIs do setor: atendimento, horários, cozinha e entrega."""

from __future__ import annotations

import sqlite3
import time
from collections import defaultdict
from datetime import datetime
from typing import Any, Iterable

from ..kitchen import settings as kitchen_settings

MINUTE = 60_000


def _now() -> int:
    return int(time.time() * 1000)


def _first(times: Iterable[tuple[str, int]], statuses: tuple[str, ...]) -> int | None:
    for status, ts in times:
        if status in statuses:
            return int(ts)
    return None


def _minutes(start: int, end: int) -> float:
    return round((end - start) / MINUTE, 1)


def _extreme(
    items: list[dict[str, Any]], *, fastest: bool
) -> dict[str, Any] | None:
    if not items:
        return None
    key = min if fastest else max
    return key(items, key=lambda item: item["minutes"])


def _timing_summary(
    items: list[dict[str, Any]],
    *,
    tolerance: int,
) -> dict[str, Any]:
    if not items:
        return {
            "count": 0,
            "average_minutes": 0.0,
            "fastest": None,
            "slowest": None,
            "on_time_pct": 0,
        }
    durations = [item["minutes"] for item in items]
    on_time = sum(1 for value in durations if value <= tolerance)
    return {
        "count": len(items),
        "average_minutes": round(sum(durations) / len(durations), 1),
        "fastest": _extreme(items, fastest=True),
        "slowest": _extreme(items, fastest=False),
        "on_time_pct": round(100 * on_time / len(items)),
    }


def sector_kpis(conn: sqlite3.Connection, *, days: int = 30) -> dict[str, Any]:
    days = max(1, min(int(days), 365))
    now = _now()
    begin = now - days * 86_400_000
    orders = [
        dict(row)
        for row in conn.execute(
            """SELECT o.id, o.number, o.status, o.total_cents, o.payment_status,
                      o.created_at, o.updated_at, c.name AS customer
               FROM orders o JOIN customers c ON c.id = o.customer_id
               WHERE o.created_at >= ?
               ORDER BY o.created_at""",
            (begin,),
        )
    ]
    ids = [order["id"] for order in orders]
    events: dict[str, list[tuple[str, int]]] = defaultdict(list)
    if ids:
        placeholders = ",".join("?" for _ in ids)
        for row in conn.execute(
            f"""SELECT order_id, to_status, ts FROM order_events
                WHERE order_id IN ({placeholders})
                ORDER BY ts""",
            ids,
        ):
            events[row["order_id"]].append((row["to_status"], int(row["ts"])))

    kitchen_tolerance = kitchen_settings.get_tolerance_minutes(conn)
    delivery_tolerance = kitchen_settings.get_delivery_tolerance_minutes(conn)
    kitchen_items: list[dict[str, Any]] = []
    delivery_items: list[dict[str, Any]] = []
    total_items: list[dict[str, Any]] = []
    hourly = [0] * 24
    for order in orders:
        hour = datetime.fromtimestamp(int(order["created_at"]) / 1000).hour
        hourly[hour] += 1
        times = events.get(order["id"], [])
        base = {
            "number": order["number"],
            "customer": order["customer"],
        }
        kitchen_start = _first(
            times, ("paid_confirmed", "dispatched", "in_production")
        )
        kitchen_end = _first(
            times, ("ready", "out_for_delivery", "delivered", "picked_up")
        )
        if kitchen_start and kitchen_end and kitchen_end > kitchen_start:
            kitchen_items.append(
                {**base, "minutes": _minutes(kitchen_start, kitchen_end)}
            )
        delivery_start = _first(times, ("out_for_delivery",))
        delivery_end = _first(times, ("delivered",))
        if delivery_start and delivery_end and delivery_end > delivery_start:
            delivery_items.append(
                {**base, "minutes": _minutes(delivery_start, delivery_end)}
            )
        total_end = _first(times, ("delivered", "picked_up"))
        if total_end and total_end > int(order["created_at"]):
            total_items.append(
                {
                    **base,
                    "minutes": _minutes(int(order["created_at"]), total_end),
                }
            )

    sentiment = {"positive": 0, "neutral": 0, "negative": 0}
    for row in conn.execute(
        """SELECT COALESCE(sentiment, 'neutral') AS sentiment, COUNT(*) AS n
           FROM whatsapp_messages
           WHERE direction = 'in' AND COALESCE(sent_at, created_at) >= ?
           GROUP BY COALESCE(sentiment, 'neutral')""",
        (begin,),
    ):
        key = str(row["sentiment"])
        if key in sentiment:
            sentiment[key] = int(row["n"])
    sentiment_total = sum(sentiment.values())
    sentiment_data = {
        **sentiment,
        "total": sentiment_total,
        "positive_pct": round(100 * sentiment["positive"] / sentiment_total)
        if sentiment_total
        else 0,
        "neutral_pct": round(100 * sentiment["neutral"] / sentiment_total)
        if sentiment_total
        else 0,
        "negative_pct": round(100 * sentiment["negative"] / sentiment_total)
        if sentiment_total
        else 0,
    }

    peak = sorted(
        (
            {"hour": hour, "label": f"{hour:02d}h", "count": count}
            for hour, count in enumerate(hourly)
            if count
        ),
        key=lambda item: (-item["count"], item["hour"]),
    )[:3]

    paid_orders = [
        order for order in orders if order["payment_status"] == "confirmed"
    ]
    revenue_cents = sum(int(order["total_cents"]) for order in paid_orders)
    delivered = sum(
        1 for order in orders if order["status"] in ("delivered", "picked_up")
    )
    canceled = sum(
        1 for order in orders if order["status"] in ("canceled", "refunded")
    )

    return {
        "period_days": days,
        "generated_at": now,
        "orders": {
            "total": len(orders),
            "delivered": delivered,
            "canceled": canceled,
            "revenue_cents": revenue_cents,
            "average_ticket_cents": (
                revenue_cents // len(paid_orders) if paid_orders else 0
            ),
        },
        "sentiment": sentiment_data,
        "peak": {
            "top": peak,
            "hourly": hourly,
        },
        "kitchen": _timing_summary(kitchen_items, tolerance=kitchen_tolerance),
        "delivery": _timing_summary(delivery_items, tolerance=delivery_tolerance),
        "total_time": _timing_summary(total_items, tolerance=10_000),
        "tolerances": {
            "kitchen_minutes": kitchen_tolerance,
            "delivery_minutes": delivery_tolerance,
        },
    }
