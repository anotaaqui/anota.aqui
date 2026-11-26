"""Gestão de gastos: categorias, fornecedores, regras e saídas."""

from __future__ import annotations

import sqlite3
import time
from datetime import datetime
from typing import Any

from ..ids import uuid7
from .classify import (
    ExpenseError,
    document_type,
    format_document,
    infer_person_type,
    normalize,
    only_digits,
    require_category,
)

PERIOD_MAX = 365


def _now() -> int:
    return int(time.time() * 1000)


def _slug(text: str) -> str:
    return normalize(text).replace(" ", "_")[:40] or "categoria"


def categories(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in conn.execute(
            "SELECT id, name, slug, sort FROM expense_categories ORDER BY sort, name"
        )
    ]


def vendors(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in conn.execute(
            """SELECT v.*, c.name AS default_category_name
               FROM expense_vendors v
               LEFT JOIN expense_categories c ON c.id = v.default_category_id
               ORDER BY v.name"""
        )
    ]


def rules(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in conn.execute(
            """SELECT r.*, c.name AS category_name, v.name AS vendor_name
               FROM expense_rules r
               JOIN expense_categories c ON c.id = r.category_id
               LEFT JOIN expense_vendors v ON v.id = r.vendor_id
               WHERE r.active = 1
               ORDER BY LENGTH(r.pattern) DESC, r.priority DESC"""
        )
    ]


def create_category(conn: sqlite3.Connection, name: str) -> dict[str, Any]:
    name = (name or "").strip()
    if len(name) < 2:
        raise ExpenseError("informe um nome de categoria")
    slug = _slug(name)
    existing = conn.execute(
        "SELECT 1 FROM expense_categories WHERE slug = ? OR name = ?", (slug, name)
    ).fetchone()
    if existing:
        raise ExpenseError("categoria já existe")
    category_id = f"cat_{slug}"
    now = _now()
    sort = conn.execute("SELECT COALESCE(MAX(sort), 0) + 10 AS n FROM expense_categories").fetchone()["n"]
    conn.execute(
        """INSERT INTO expense_categories (id, name, slug, sort, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (category_id, name, slug, sort, now, now),
    )
    return {"id": category_id, "name": name, "slug": slug, "sort": sort}


def delete_category(conn: sqlite3.Connection, category_id: str) -> None:
    used = conn.execute(
        "SELECT 1 FROM expenses WHERE category_id = ? LIMIT 1", (category_id,)
    ).fetchone()
    if used:
        raise ExpenseError("categoria em uso por gastos")
    conn.execute("DELETE FROM expense_categories WHERE id = ?", (category_id,))


def ensure_vendor(
    conn: sqlite3.Connection,
    *,
    name: str | None,
    document: str | None = None,
    category_id: str | None = None,
    person_type: str | None = None,
) -> dict[str, Any] | None:
    name = (name or "").strip()
    digits = only_digits(document)
    if not name and not digits:
        return None

    existing = None
    if digits:
        existing = conn.execute(
            "SELECT * FROM expense_vendors WHERE document = ?", (digits,)
        ).fetchone()
    if existing is None and name:
        existing = conn.execute(
            "SELECT * FROM expense_vendors WHERE normalized_name = ? ORDER BY created_at LIMIT 1",
            (normalize(name),),
        ).fetchone()

    inferred = infer_person_type(digits, name, person_type)
    now = _now()
    if existing is not None:
        changes: dict[str, Any] = {"updated_at": now}
        if digits and not existing["document"]:
            changes["document"] = digits
            changes["document_type"] = document_type(digits)
        if category_id and not existing["default_category_id"]:
            changes["default_category_id"] = category_id
        if inferred != "unknown" and existing["person_type"] == "unknown":
            changes["person_type"] = inferred
        if changes:
            assignments = ", ".join(f"{key} = ?" for key in changes)
            conn.execute(
                f"UPDATE expense_vendors SET {assignments} WHERE id = ?",
                (*changes.values(), existing["id"]),
            )
        row = conn.execute(
            "SELECT * FROM expense_vendors WHERE id = ?", (existing["id"],)
        ).fetchone()
        return dict(row)

    vendor_id = uuid7(now)
    doc_type = document_type(digits)
    conn.execute(
        """INSERT INTO expense_vendors
           (id, name, normalized_name, document, document_type, person_type,
            default_category_id, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            vendor_id,
            name or format_document(digits),
            normalize(name),
            digits or None,
            doc_type,
            inferred,
            category_id,
            now,
            now,
        ),
    )
    return dict(conn.execute("SELECT * FROM expense_vendors WHERE id = ?", (vendor_id,)).fetchone())


def match_rule(conn: sqlite3.Connection, description: str) -> dict[str, Any] | None:
    text = normalize(description)
    if not text:
        return None
    for row in conn.execute(
        """SELECT * FROM expense_rules
           WHERE active = 1
           ORDER BY LENGTH(pattern) DESC, priority DESC"""
    ):
        if normalize(row["pattern"]) and normalize(row["pattern"]) in text:
            return dict(row)
    return None


def save_rule(
    conn: sqlite3.Connection,
    *,
    pattern: str,
    category_id: str,
    vendor_id: str | None = None,
    priority: int = 80,
) -> dict[str, Any]:
    clean = normalize(pattern)
    if len(clean) < 3:
        raise ExpenseError("padrão muito curto")
    if conn.execute("SELECT 1 FROM expense_categories WHERE id = ?", (category_id,)).fetchone() is None:
        raise ExpenseError("categoria inválida")
    rule_id = uuid7(_now())
    conn.execute(
        """INSERT INTO expense_rules (id, pattern, category_id, vendor_id, priority, active, created_at)
           VALUES (?, ?, ?, ?, ?, 1, ?)""",
        (rule_id, clean, category_id, vendor_id, priority, _now()),
    )
    return dict(conn.execute("SELECT * FROM expense_rules WHERE id = ?", (rule_id,)).fetchone())


def delete_rule(conn: sqlite3.Connection, rule_id: str) -> None:
    conn.execute("DELETE FROM expense_rules WHERE id = ?", (rule_id,))


def _public(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["document_formatted"] = format_document(
        item.get("counterparty_document")
    ) or item.get("counterparty_document")
    return item


def create_manual(
    conn: sqlite3.Connection,
    *,
    description: str,
    amount_cents: int,
    date_ms: int,
    category_id: str | None = None,
    vendor_id: str | None = None,
    vendor_name: str | None = None,
    vendor_document: str | None = None,
    person_type: str | None = None,
    notes: str | None = None,
    environment: str = "production",
    create_rule: bool = False,
) -> dict[str, Any]:
    description = (description or "").strip()
    if len(description) < 2:
        raise ExpenseError("informe a descrição do gasto")
    if amount_cents <= 0:
        raise ExpenseError("valor precisa ser maior que zero")

    vendor_row = None
    if vendor_id:
        vendor_row = conn.execute(
            "SELECT * FROM expense_vendors WHERE id = ?", (vendor_id,)
        ).fetchone()
    if vendor_row is None:
        vendor_row = ensure_vendor(
            conn,
            name=vendor_name,
            document=vendor_document,
            category_id=category_id,
            person_type=person_type,
        )

    document = only_digits(vendor_document) or (
        vendor_row["document"] if vendor_row is not None else ""
    )
    name = (vendor_row["name"] if vendor_row is not None else vendor_name) or None
    person = infer_person_type(document, name, person_type)

    if not category_id and vendor_row is not None:
        category_id = vendor_row["default_category_id"]
    category_source = "manual" if category_id else "none"
    if not category_id:
        rule = match_rule(conn, description)
        if rule is not None:
            category_id = rule["category_id"]
            category_source = "rule"
    require_category(person, category_id)

    now = _now()
    expense_id = uuid7(now)
    conn.execute(
        """INSERT INTO expenses
           (id, provider, provider_id, status, amount_cents, currency, description,
            operation_type, payment_method, counterparty_name, counterparty_document,
            counterparty_document_type, person_type, counterparty_bank, category_id,
            vendor_id, category_source, notes, date, environment, raw_hash, synced_at,
            created_at, updated_at)
           VALUES (?, 'manual', NULL, 'approved', ?, 'BRL', ?, 'manual', NULL, ?, ?, ?,
                   ?, NULL, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?)""",
        (
            expense_id,
            amount_cents,
            description,
            name,
            document or None,
            document_type(document),
            person,
            category_id,
            vendor_row["id"] if vendor_row is not None else None,
            category_source,
            notes,
            date_ms,
            environment,
            now,
            now,
        ),
    )
    if create_rule and category_id:
        save_rule(conn, pattern=description[:60], category_id=category_id)
    return dict(conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone())


def classify(
    conn: sqlite3.Connection,
    expense_id: str,
    *,
    category_id: str | None,
    vendor_id: str | None = None,
    vendor_name: str | None = None,
    vendor_document: str | None = None,
    person_type: str | None = None,
    notes: str | None = None,
    create_rule: bool = False,
) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
    if row is None:
        raise ExpenseError("gasto não encontrado")

    vendor_row = None
    if vendor_id:
        vendor_row = conn.execute(
            "SELECT * FROM expense_vendors WHERE id = ?", (vendor_id,)
        ).fetchone()
    if vendor_row is None and (vendor_name or vendor_document):
        vendor_row = ensure_vendor(
            conn,
            name=vendor_name or row["counterparty_name"],
            document=vendor_document or row["counterparty_document"],
            category_id=category_id,
            person_type=person_type,
        )

    document = only_digits(vendor_document) or only_digits(row["counterparty_document"])
    if vendor_row is not None:
        document = document or only_digits(vendor_row["document"])
    name = (vendor_row["name"] if vendor_row is not None else vendor_name) or row["counterparty_name"]
    person = infer_person_type(document, name, person_type or row["person_type"])

    if not category_id and vendor_row is not None:
        category_id = vendor_row["default_category_id"]
    require_category(person, category_id)

    now = _now()
    conn.execute(
        """UPDATE expenses SET
             category_id = ?, vendor_id = ?, counterparty_name = ?,
             counterparty_document = ?, counterparty_document_type = ?,
             person_type = ?, category_source = ?, notes = COALESCE(?, notes),
             updated_at = ?
           WHERE id = ?""",
        (
            category_id,
            vendor_row["id"] if vendor_row is not None else row["vendor_id"],
            name,
            document or None,
            document_type(document),
            person,
            "manual" if category_id else row["category_source"],
            notes,
            now,
            expense_id,
        ),
    )
    if create_rule and category_id:
        pattern = normalize(row["description"])[:60]
        if len(pattern) >= 3:
            save_rule(conn, pattern=pattern, category_id=category_id)
    return dict(conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone())


def stats(
    conn: sqlite3.Connection,
    *,
    days: int = 30,
    person: str | None = None,
    category: str | None = None,
    query: str | None = None,
) -> dict[str, Any]:
    days = max(1, min(days, PERIOD_MAX))
    now = _now()
    begin = now - days * 86_400_000
    rows = [
        dict(row)
        for row in conn.execute(
            """SELECT e.*, c.name AS category_name, v.name AS vendor_name
               FROM expenses e
               LEFT JOIN expense_categories c ON c.id = e.category_id
               LEFT JOIN expense_vendors v ON v.id = e.vendor_id
               WHERE e.date >= ?
               ORDER BY e.date DESC""",
            (begin,),
        )
    ]

    if person in ("pj", "pf", "unknown"):
        rows = [row for row in rows if row["person_type"] == person]
    if category == "uncategorized":
        rows = [row for row in rows if not row["category_id"]]
    elif category:
        rows = [row for row in rows if row["category_id"] == category]
    if query:
        needle = normalize(query)
        rows = [
            row
            for row in rows
            if needle
            in normalize(
                " ".join(
                    str(row.get(key) or "")
                    for key in (
                        "description",
                        "counterparty_name",
                        "counterparty_document",
                        "category_name",
                        "vendor_name",
                    )
                )
            )
        ]

    total = sum(row["amount_cents"] for row in rows)

    by_category: dict[str, dict[str, Any]] = {}
    by_vendor: dict[str, dict[str, Any]] = {}
    by_person = {"pj": 0, "pf": 0, "unknown": 0}
    for row in rows:
        key = row["category_id"] or "none"
        group = by_category.setdefault(
            key,
            {
                "id": row["category_id"] or "none",
                "name": row["category_name"] or "Sem categoria",
                "count": 0,
                "amount_cents": 0,
            },
        )
        group["count"] += 1
        group["amount_cents"] += row["amount_cents"]

        vendor_key = row["vendor_id"] or f"name:{normalize(row['counterparty_name'] or 'sem fornecedor')}"
        vendor_group = by_vendor.setdefault(
            vendor_key,
            {
                "id": row["vendor_id"],
                "name": row["vendor_name"] or row["counterparty_name"] or "Sem fornecedor",
                "person_type": row["person_type"],
                "count": 0,
                "amount_cents": 0,
            },
        )
        vendor_group["count"] += 1
        vendor_group["amount_cents"] += row["amount_cents"]
        by_person[row["person_type"]] += row["amount_cents"]

    series = []
    for offset in range(13, -1, -1):
        day = now - offset * 86_400_000
        key = datetime.fromtimestamp(day / 1000).strftime("%Y-%m-%d")
        day_total = sum(
            row["amount_cents"]
            for row in rows
            if row["date"] and datetime.fromtimestamp(row["date"] / 1000).strftime("%Y-%m-%d") == key
        )
        series.append(
            {
                "date": key,
                "label": datetime.fromtimestamp(day / 1000).strftime("%d/%m"),
                "amount_cents": day_total,
            }
        )

    uncategorized = [row for row in rows if not row["category_id"]]
    uncategorized_pj = [row for row in uncategorized if row["person_type"] == "pj"]

    return {
        "period_days": days,
        "totals": {
            "count": len(rows),
            "amount_cents": total,
            "average_cents": (total // len(rows)) if rows else 0,
            "pj_cents": by_person["pj"],
            "pf_cents": by_person["pf"],
            "unknown_cents": by_person["unknown"],
            "uncategorized": len(uncategorized),
            "uncategorized_pj": len(uncategorized_pj),
            "uncategorized_pj_cents": sum(row["amount_cents"] for row in uncategorized_pj),
            "imported": sum(1 for row in rows if row["provider"] == "mercadopago_csv"),
            "manual": sum(1 for row in rows if row["provider"] == "manual"),
        },
        "by_category": sorted(
            by_category.values(), key=lambda item: item["amount_cents"], reverse=True
        ),
        "by_vendor": sorted(
            by_vendor.values(), key=lambda item: item["amount_cents"], reverse=True
        )[:12],
        "by_person": by_person,
        "series": series,
        "categories": categories(conn),
        "vendors": vendors(conn),
        "rules": rules(conn),
        "expenses": [
            {
                **row,
                "document_formatted": format_document(row["counterparty_document"]),
            }
            for row in rows[:300]
        ],
    }
