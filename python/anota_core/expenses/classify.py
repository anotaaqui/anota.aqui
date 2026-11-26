"""Classificação de gastos: tipo de pessoa, documento e normalização."""

from __future__ import annotations

import re
import unicodedata

PERSON_LABELS = {
    "pj": "Pessoa jurídica",
    "pf": "Pessoa física",
    "unknown": "Não identificado",
}


class ExpenseError(ValueError):
    pass


def only_digits(value: str | None) -> str:
    return re.sub(r"\D", "", value or "")


def normalize(text: str | None) -> str:
    value = unicodedata.normalize("NFKD", text or "")
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def document_type(document: str | None) -> str | None:
    digits = only_digits(document)
    if len(digits) == 14:
        return "CNPJ"
    if len(digits) == 11:
        return "CPF"
    return None


def format_document(document: str | None) -> str | None:
    digits = only_digits(document)
    if len(digits) == 11:
        return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}"
    if len(digits) == 14:
        return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"
    return document or None


PJ_HINTS = (
    "ltda",
    "eireli",
    "s a",
    " sa ",
    "me ",
    "epp",
    "comercio",
    "industria",
    "distribuidora",
    "atacado",
    "supermercado",
    "restaurante",
    "lanchonete",
    "padaria",
)


def infer_person_type(
    document: str | None,
    name: str | None = None,
    explicit: str | None = None,
) -> str:
    """Documento manda; depois a escolha explícita; depois o nome."""
    digits = only_digits(document)
    if len(digits) == 14:
        return "pj"
    if len(digits) == 11:
        return "pf"
    if explicit in ("pj", "pf"):
        return explicit
    normalized = f" {normalize(name)} "
    for hint in PJ_HINTS:
        if hint in normalized:
            return "pj"
    return "unknown"


def require_category(person_type: str, category_id: str | None) -> None:
    if person_type == "pj" and not category_id:
        raise ExpenseError("gasto para CNPJ exige categoria")
