"""Extração simples de endereço em mensagens do WhatsApp."""

from __future__ import annotations

import re
from typing import Any, Iterable

ADDRESS_RE = re.compile(
    r"\b(rua|avenida|av\.?|travessa|tv\.?|alameda|estrada|rodovia)\s+"
    r"([^\n,;]+?)[,\s]+(?:n[º°o]?\.?\s*)?(\d{1,5}[a-zA-Z]?)\b",
    re.IGNORECASE,
)
CEP_RE = re.compile(r"\b(\d{5}-?\d{3})\b")


def parse_address(texts: Iterable[str]) -> dict[str, Any] | None:
    for text in reversed(list(texts)):
        body = str(text or "")
        match = ADDRESS_RE.search(body)
        if match:
            address: dict[str, Any] = {
                "street": f"{match.group(1)} {match.group(2)}".strip(" ,.-"),
                "number": match.group(3),
            }
            cep = CEP_RE.search(body)
            if cep:
                address["postal_code"] = cep.group(1)
            return address
    return None
