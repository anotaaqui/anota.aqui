#!/usr/bin/env python3
"""Normaliza scripts .ps1 para ASCII estrito.

O Windows PowerShell 5.1 le um .ps1 sem BOM usando a codepage ANSI; caracteres
UTF-8 multibyte quebram o parser. Manter os scripts em ASCII evita o problema
em qualquer maquina.

Uso: python tools/ascii-ps1.py installer/install.ps1
"""
from __future__ import annotations

import sys
import unicodedata
from pathlib import Path

REPLACEMENTS = {
    "\u2014": "-",  # em dash
    "\u2013": "-",  # en dash
    "\u201c": '"',
    "\u201d": '"',
    "\u2018": "'",
    "\u2019": "'",
    "\u2026": "...",
    "\u00a0": " ",
}


def normalize(path: Path) -> int:
    text = path.read_text(encoding="utf-8")
    for source, target in REPLACEMENTS.items():
        text = text.replace(source, target)

    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if ord(ch) < 128)

    path.write_text(text, encoding="ascii", newline="\n")
    return text.count("\n")


def main(argv: list[str]) -> int:
    if not argv:
        print("informe um ou mais arquivos .ps1", file=sys.stderr)
        return 2

    for name in argv:
        path = Path(name)
        if not path.exists():
            print(f"ausente: {path}", file=sys.stderr)
            return 1
        lines = normalize(path)
        print(f"ascii: {path} ({lines} linhas)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
