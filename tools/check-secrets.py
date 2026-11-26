#!/usr/bin/env python3
"""Varredura de credenciais em arquivos versionados.

Roda no CI e localmente. Não substitui um secret scanner completo, mas barra
os formatos que este projeto realmente manipula: tokens do Mercado Pago,
tokens do GitHub, chaves privadas e segredos colados em código.

Uso:
    python tools/check-secrets.py
"""

from __future__ import annotations

import re
import subprocess
import sys

PATTERNS: dict[str, re.Pattern[str]] = {
    "token do Mercado Pago": re.compile(
        r"\b(?:APP_USR|TEST)-\d{10,}-[A-Za-z0-9][A-Za-z0-9-]{10,}"
    ),
    "token do GitHub": re.compile(
        r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b"
    ),
    "chave privada": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "chave AWS": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "chave Google": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    "chave OpenAI": re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    "token Slack": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    "Bearer literal": re.compile(r"Bearer\s+[A-Za-z0-9_\-.]{20,}"),
    "client_secret literal": re.compile(
        r"client_secret\s*[:=]\s*[\"'][^\"']{8,}[\"']", re.I
    ),
    "senha literal": re.compile(
        r"(?:password|passwd|senha)\s*[:=]\s*[\"'][^\"']{6,}[\"']", re.I
    ),
}

# Valores usados de propósito em testes. Nunca são credenciais reais.
ALLOWED = {
    "APP_USR-1234567890-abcdef",
    "TEST-1234567890",
}

SKIP_SUFFIXES = (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf",
    ".woff", ".woff2", ".ttf", ".zip", ".xpi", ".bin",
)


def tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z"], capture_output=True, check=True
    )
    return [item for item in result.stdout.decode("utf-8").split("\0") if item]


def main() -> int:
    findings: list[tuple[str, int, str, str]] = []
    scanned = 0

    for path in tracked_files():
        if path.lower().endswith(SKIP_SUFFIXES):
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        except OSError:
            continue
        if "\x00" in text[:1000]:
            continue
        scanned += 1
        for line_number, line in enumerate(text.splitlines(), start=1):
            for label, pattern in PATTERNS.items():
                for match in pattern.finditer(line):
                    value = match.group(0)
                    if value in ALLOWED or any(item in value for item in ALLOWED):
                        continue
                    masked = f"{value[:6]}... ({len(value)} caracteres)"
                    findings.append((path, line_number, label, masked))

    for path, line_number, label, masked in findings:
        print(f"{path}:{line_number}: {label}: {masked}")

    if findings:
        print(f"\n{len(findings)} possível(is) credencial(is) encontrada(s).")
        print("Remova do código e rotacione o segredo antes de commitar.")
        return 1

    print(f"ok    {scanned} arquivo(s) versionado(s) sem credenciais aparentes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
