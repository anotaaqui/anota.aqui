"""UUIDv7 ordenável por criação, sem dependências externas."""

from __future__ import annotations

import os
import time

HEX = "0123456789abcdef"


def uuid7(now_ms: int | None = None) -> str:
    """Gera um UUIDv7: 48 bits de timestamp + 74 bits aleatórios."""
    timestamp = int(time.time() * 1000) if now_ms is None else int(now_ms)
    if timestamp < 0 or timestamp >= 1 << 48:
        raise ValueError(f"timestamp fora do intervalo de 48 bits: {timestamp}")

    raw = bytearray(os.urandom(16))
    raw[0:6] = timestamp.to_bytes(6, "big")
    raw[6] = (raw[6] & 0x0F) | 0x70
    raw[8] = (raw[8] & 0x3F) | 0x80

    text = raw.hex()
    return f"{text[0:8]}-{text[8:12]}-{text[12:16]}-{text[16:20]}-{text[20:]}"
