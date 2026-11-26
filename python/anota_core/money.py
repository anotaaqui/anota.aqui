"""Dinheiro sempre em centavos inteiros."""

from __future__ import annotations

import re
from collections.abc import Iterable

_NON_NUMERIC = re.compile(r"[^\d.,-]")
_THOUSANDS_TAIL = re.compile(r"\.\d{3}$")


def assert_cents(value: int, label: str = "valor") -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{label} deve ser inteiro em centavos (recebido {value!r})")
    if value < 0:
        raise ValueError(f"{label} nao pode ser negativo (recebido {value})")
    return value


def sum_cents(values: Iterable[int]) -> int:
    return sum(assert_cents(value) for value in values)


def brl_to_cents(text: str) -> int:
    """Converte "R$ 1.234,56", "1234,56", "1234.56" ou "1234" em centavos."""
    raw = _NON_NUMERIC.sub("", str(text)).strip()
    if not raw:
        raise ValueError("valor vazio")

    negative = raw.startswith("-")
    cleaned = raw.replace("-", "")

    if "," in cleaned:
        normalized = cleaned.replace(".", "").replace(",", ".")
    elif _THOUSANDS_TAIL.search(cleaned):
        normalized = cleaned.replace(".", "")
    else:
        normalized = cleaned

    parts = normalized.split(".")
    if len(parts) > 2:
        raise ValueError(f"valor invalido: {text}")

    whole = int(parts[0] or "0")
    frac = int((parts[1] if len(parts) > 1 else "").ljust(2, "0")[:2])

    cents = whole * 100 + frac
    return -cents if negative else cents


def cents_to_brl(cents: int) -> str:
    integer = int(cents)
    sign = "-" if integer < 0 else ""
    absolute = abs(integer)
    whole = f"{absolute // 100:,}".replace(",", ".")
    frac = f"{absolute % 100:02d}"
    return f"{sign}R$ {whole},{frac}"
