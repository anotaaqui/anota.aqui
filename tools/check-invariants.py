#!/usr/bin/env python3
"""Verifica os invariantes de segurança do produto.

1. O módulo do WhatsApp não contém caminho de envio.
2. Nenhum código lê o clipboard.
3. Nenhum link abre o WhatsApp com texto pré-preenchido.

Uso: python tools/check-invariants.py
Exit code 1 se qualquer invariante falhar.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WHATSAPP_DIR = ROOT / "python" / "anota_core" / "whatsapp"
PY_SRC_DIR = ROOT / "python" / "anota_core"
TS_SRC_DIR = ROOT / "core" / "src"

# Padrões proibidos no módulo de WhatsApp: qualquer um abriria caminho de envio.
FORBIDDEN_IN_WHATSAPP = {
    "KeyboardEvent": r"\bKeyboardEvent\b",
    "keydown": r"\bkeydown\b",
    "keypress": r"\bkeypress\b",
    "keyup": r"\bkeyup\b",
    "dispatchEvent": r"\bdispatchEvent\s*\(",
    "form.submit()": r"\.submit\s*\(",
    "requestSubmit": r"\brequestSubmit\b",
    "element.click()": r"\.click\s*\(",
    "input.dispatchKeyEvent": r"\bdispatchKeyEvent\b",
    "clipboard.read": r"clipboard\.read(?:Text)?\b",
    "readText()": r"\breadText\s*\(",
    "text= na URL": r"[?&]text=",
    "wa.me": r"\bwa\.me\b",
}

# Links que abrem conversa com texto já preenchido.
FORBIDDEN_URLS = (
    "web.whatsapp.com/send?text=",
    "api.whatsapp.com/send?text=",
    "wa.me/?text=",
)

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)
    print(f"FAIL  {msg}")


def ok(msg: str) -> None:
    print(f"ok    {msg}")


def strip_comments(source: str) -> str:
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    source = re.sub(r"(?<!:)//[^\n]*", "", source)
    source = re.sub(r"#(?!\s*type:)[^\n]*", "", source)
    return source


def check_whatsapp_module() -> None:
    files = sorted(WHATSAPP_DIR.glob("*.py"))
    if not files:
        fail("nenhum módulo em python/anota_core/whatsapp")
        return

    for path in files:
        code = strip_comments(path.read_text(encoding="utf-8"))
        lines = code.splitlines()

        for label, pattern in FORBIDDEN_IN_WHATSAPP.items():
            regex = re.compile(pattern)
            for number, line in enumerate(lines, start=1):
                if regex.search(line):
                    fail(f"{path.name}:{number}: padrão proibido '{label}'")

        for match in re.finditer(r"^def\s+(send|enviar|submit)\w*", code, re.M):
            fail(f"{path.name}: define função de envio '{match.group(1)}'")

    ok(f"{len(files)} módulo(s) de WhatsApp sem caminho de envio")


def check_no_clipboard_read() -> None:
    offenders = []
    for path in sorted(PY_SRC_DIR.rglob("*.py")):
        code = strip_comments(path.read_text(encoding="utf-8"))
        if re.search(r"clipboard\.read|readText\s*\(", code):
            offenders.append(str(path.relative_to(ROOT)))
    if offenders:
        fail(f"leitura de clipboard em: {offenders}")
    else:
        ok("nenhuma leitura de clipboard")


def check_composer_sem_envio() -> None:
    path = WHATSAPP_DIR / "composer.py"
    if not path.exists():
        fail("composer.py ausente")
        return
    code = strip_comments(path.read_text(encoding="utf-8"))
    proibidos = {
        "tecla Enter": r"[\"'](?:Enter|Return|NumpadEnter)[\"']",
        "código Enter": r"\\ue007",
        "submit": r"\.submit\s*\(",
        "requestSubmit": r"\brequestSubmit\b",
        "click": r"\.click\s*\(",
    }
    for label, pattern in proibidos.items():
        if re.search(pattern, code, re.I):
            fail(f"composer.py contém '{label}'")
    if re.search(r"^def\s+(send|enviar|submit)\w*", code, re.M):
        fail("composer.py define função de envio")
    ok("preenchimento do campo sem tecla de envio")


def check_no_prefilled_links() -> None:
    roots = [PY_SRC_DIR, TS_SRC_DIR]
    offenders = []
    for root in roots:
        for pattern in ("*.py", "*.ts", "*.js"):
            for path in root.rglob(pattern):
                text = path.read_text(encoding="utf-8", errors="ignore")
                for needle in FORBIDDEN_URLS:
                    if needle in text:
                        offenders.append(f"{path.relative_to(ROOT)}: {needle}")
    if offenders:
        fail(f"link de envio no código: {offenders}")
    else:
        ok("nenhum link de WhatsApp com texto pré-preenchido")


def main() -> int:
    print("== invariantes ==")
    check_whatsapp_module()
    check_composer_sem_envio()
    check_no_clipboard_read()
    check_no_prefilled_links()

    print()
    if failures:
        print(f"{len(failures)} falha(s)")
        return 1
    print("todos os invariantes mantidos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
