"""Importação do relatório 'Dinheiro em conta' do Mercado Pago (CSV)."""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import re
import unicodedata
from datetime import datetime
from typing import Any

from ..ids import uuid7
from . import repo
from .classify import ExpenseError, document_type, infer_person_type, only_digits

MAX_BYTES = 4 * 1024 * 1024

ALIASES: dict[str, tuple[str, ...]] = {
    "id": (
        "source_id",
        "id",
        "transaction_id",
        "settlement_id",
        "source",
        "source id",
        "operation_id",
    ),
    "type": (
        "transaction_type",
        "type",
        "tipo",
        "transaction_type_id",
        "operation_type",
        "movement_type",
    ),
    "amount": (
        "transaction_amount",
        "amount",
        "valor",
        "gross_amount",
        "real_transaction_amount",
    ),
    "currency": ("transaction_currency", "currency", "currency_id", "moeda"),
    "date": ("transaction_date", "date", "data", "created_date", "date_created"),
    "fee": ("fee_amount", "fee", "taxa"),
    "net": ("settlement_net_amount", "net_amount", "net", "liquido"),
    "description": ("description", "descricao", "detail", "details", "concept"),
    "reference": ("external_reference", "reference", "referencia"),
    "counterparty_name": (
        "counterparty_name",
        "receiver_name",
        "destination_name",
        "payer_name",
        "nome",
        "beneficiario",
    ),
    "counterparty_document": (
        "counterparty_document",
        "receiver_document",
        "destination_document",
        "payer_document",
        "document",
        "documento",
        "identification",
        "cpf_cnpj",
    ),
    "counterparty_bank": ("counterparty_bank", "bank", "banco", "destination_bank"),
    "tags": ("transaction_tags", "tags", "etiquetas"),
}

OUT_TYPES = (
    "withdrawal",
    "withdraw",
    "payout",
    "debit",
    "refund",
    "dispute",
    "chargeback",
    "transfer_out",
    "pix_sent",
    "money_transfer",
    "saque",
    "envio",
    "transferencia_enviada",
    "estorno",
    "contestacao",
)

TYPE_LABELS = {
    "withdrawal": "Retirada",
    "withdraw": "Retirada",
    "payout": "Transferência enviada",
    "debit": "Débito",
    "refund": "Estorno",
    "dispute": "Contestação",
    "chargeback": "Chargeback",
    "transfer_out": "Transferência enviada",
    "pix_sent": "Pix enviado",
    "money_transfer": "Transferência enviada",
    "saque": "Saque",
    "envio": "Envio",
    "transferencia enviada": "Transferência enviada",
    "estorno": "Estorno",
    "contestacao": "Contestação",
}


def _header(value: str) -> str:
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().strip().strip('"')
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def decode(content_base64: str) -> str:
    try:
        raw = base64.b64decode(content_base64, validate=True)
    except Exception as error:  # noqa: BLE001
        raise ExpenseError("arquivo inválido") from error
    if len(raw) > MAX_BYTES:
        raise ExpenseError("arquivo maior que 4 MB")
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ExpenseError("não foi possível ler o arquivo")


def parse_amount(value: Any) -> int | None:
    text = str(value or "").strip().replace("R$", "").replace(" ", "").replace("\u00a0", "")
    if not text:
        return None
    negative = text.startswith("-") or (text.startswith("(") and text.endswith(")"))
    text = text.strip("()-")
    if not text:
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        cents = int(round(float(text) * 100))
    except ValueError:
        return None
    return -cents if negative else cents


def parse_date(value: Any) -> int | None:
    text = str(value or "").strip()
    if not text:
        return None
    candidate = text.replace("Z", "+00:00")
    try:
        return int(datetime.fromisoformat(candidate).timestamp() * 1000)
    except ValueError:
        pass
    for fmt in (
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            return int(datetime.strptime(text, fmt).timestamp() * 1000)
        except ValueError:
            continue
    return None


def _value(row: dict[str, str], key: str) -> str:
    for alias in ALIASES[key]:
        alias = _header(alias)
        if alias in row and str(row[alias]).strip():
            return str(row[alias]).strip()
    return ""


def _is_outflow(kind: str, cents: int | None) -> bool:
    normalized = _header(kind)
    if cents is not None and cents < 0:
        return True
    if not normalized:
        return False
    return any(token in normalized for token in OUT_TYPES)


def parse(content_base64: str) -> dict[str, Any]:
    text = decode(content_base64)
    lines = text.splitlines()
    if not lines:
        raise ExpenseError("arquivo vazio")

    header_line = lines[0]
    delimiter = ";" if header_line.count(";") > header_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if not reader.fieldnames:
        raise ExpenseError("cabeçalho não encontrado")

    rows: list[dict[str, Any]] = []
    skipped = 0
    duplicates = 0
    seen: set[str] = set()

    for raw in reader:
        row = {_header(key): (value or "").strip() for key, value in raw.items() if key}
        kind = _value(row, "type")
        amount = parse_amount(_value(row, "amount"))
        date_ms = parse_date(_value(row, "date"))
        if amount is None or date_ms is None or not _is_outflow(kind, amount):
            skipped += 1
            continue

        amount = abs(amount)
        if amount == 0:
            skipped += 1
            continue

        provider_id = _value(row, "id")
        if not provider_id:
            digest = hashlib.sha256(
                f"{date_ms}|{amount}|{kind}|{_value(row, 'description')}".encode()
            ).hexdigest()[:20]
            provider_id = f"csv_{digest}"
        if provider_id in seen:
            duplicates += 1
            continue
        seen.add(provider_id)

        description = _value(row, "description") or TYPE_LABELS.get(
            _header(kind)
        ) or TYPE_LABELS.get(_header(kind).replace("_", " "), "Saída no Mercado Pago")
        rows.append(
            {
                "provider_id": provider_id,
                "kind": kind or "debit",
                "amount_cents": amount,
                "date": date_ms,
                "description": description,
                "reference": _value(row, "reference"),
                "name": _value(row, "counterparty_name"),
                "document": _value(row, "counterparty_document"),
                "bank": _value(row, "counterparty_bank"),
                "currency": _value(row, "currency") or "BRL",
            }
        )

    return {
        "headers": list(reader.fieldnames),
        "rows": rows,
        "skipped": skipped,
        "duplicates": duplicates,
    }


def import_report(
    conn,
    content_base64: str,
    *,
    environment: str = "production",
) -> dict[str, Any]:
    parsed = parse(content_base64)
    created = 0
    updated = 0
    now = int(datetime.now().timestamp() * 1000)

    for item in parsed["rows"]:
        existing = conn.execute(
            "SELECT id FROM expenses WHERE provider = 'mercadopago_csv' AND provider_id = ?",
            (item["provider_id"],),
        ).fetchone()
        vendor = repo.ensure_vendor(
            conn,
            name=item["name"],
            document=item["document"],
        )
        document = only_digits(item["document"]) or (
            vendor["document"] if vendor is not None else ""
        )
        name = (vendor["name"] if vendor is not None else item["name"]) or None
        person = infer_person_type(document, name)
        category_id = vendor["default_category_id"] if vendor is not None else None
        source = "vendor" if category_id else "none"
        if not category_id:
            rule = repo.match_rule(conn, item["description"])
            if rule is not None:
                category_id = rule["category_id"]
                source = "rule"

        if existing is not None:
            conn.execute(
                """UPDATE expenses SET amount_cents = ?, date = ?, description = ?,
                     operation_type = ?, counterparty_name = COALESCE(counterparty_name, ?),
                     counterparty_document = COALESCE(counterparty_document, ?),
                     person_type = CASE WHEN person_type = 'unknown' THEN ? ELSE person_type END,
                     updated_at = ?
                   WHERE id = ?""",
                (
                    item["amount_cents"],
                    item["date"],
                    item["description"],
                    item["kind"],
                    name,
                    document or None,
                    person,
                    now,
                    existing["id"],
                ),
            )
            updated += 1
            continue

        conn.execute(
            """INSERT INTO expenses
               (id, provider, provider_id, status, amount_cents, currency, description,
                operation_type, payment_method, counterparty_name, counterparty_document,
                counterparty_document_type, person_type, counterparty_bank, category_id,
                vendor_id, category_source, notes, date, environment, raw_hash, synced_at,
                created_at, updated_at)
               VALUES (?, 'mercadopago_csv', ?, 'approved', ?, ?, ?, ?, 'pix', ?, ?, ?,
                       ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?)""",
            (
                uuid7(now),
                item["provider_id"],
                item["amount_cents"],
                item["currency"],
                item["description"],
                item["kind"],
                name,
                document or None,
                document_type(document),
                person,
                item["bank"] or None,
                category_id,
                vendor["id"] if vendor is not None else None,
                source,
                item["date"],
                environment,
                hashlib.sha256(item["provider_id"].encode()).hexdigest(),
                now,
                now,
                now,
            ),
        )
        created += 1

    return {
        "created": created,
        "updated": updated,
        "skipped": parsed["skipped"],
        "duplicates": parsed["duplicates"],
        "rows": len(parsed["rows"]),
        "headers": parsed["headers"],
    }
