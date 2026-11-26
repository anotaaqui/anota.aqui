#!/usr/bin/env python3
"""Verifica os invariantes de segurança do produto.

1. O módulo do WhatsApp não contém caminho de envio.
2. O manifesto pede permissões mínimas.
3. Nenhum módulo da extensão lê o clipboard.

Uso: python tools/check-invariants.py
Exit code 1 se qualquer invariante falhar.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WHATSAPP_DIR = ROOT / "extension" / "src" / "whatsapp"
SRC_DIR = ROOT / "extension" / "src"
MANIFEST = ROOT / "extension" / "manifest.json"

# Padrões proibidos no módulo de composição: qualquer um deles abriria caminho de envio.
FORBIDDEN_IN_WHATSAPP = {
    "KeyboardEvent": r"\bKeyboardEvent\b",
    "keydown": r"\bkeydown\b",
    "keypress": r"\bkeypress\b",
    "keyup": r"\bkeyup\b",
    "form.submit()": r"\.submit\s*\(",
    "requestSubmit": r"\brequestSubmit\b",
    "element.click()": r"\.click\s*\(",
    "clipboard.read": r"clipboard\.read(?:Text)?\b",
    "readText()": r"\breadText\s*\(",
    "text= na URL": r"[?&]text=",
}

EXPECTED_PERMISSIONS = {
    "scripting",
    "tabs",
    "storage",
    "clipboardWrite",
    "nativeMessaging",
}
EXPECTED_HOSTS = ["https://web.whatsapp.com/*", "http://127.0.0.1:8790/*"]
FORBIDDEN_PERMISSIONS = {
    "cookies",
    "debugger",
    "history",
    "downloads",
    "webRequest",
    "clipboardRead",
    "management",
    "proxy",
}

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)
    print(f"FAIL  {msg}")


def ok(msg: str) -> None:
    print(f"ok    {msg}")


def strip_comments(source: str) -> str:
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    source = re.sub(r"(?<!:)//[^\n]*", "", source)
    return source


def check_whatsapp_module() -> None:
    files = sorted(WHATSAPP_DIR.glob("*.js"))
    if not files:
        fail("nenhum módulo em extension/src/whatsapp")
        return

    for path in files:
        code = strip_comments(path.read_text(encoding="utf-8"))
        lines = code.splitlines()

        for label, pattern in FORBIDDEN_IN_WHATSAPP.items():
            regex = re.compile(pattern)
            for number, line in enumerate(lines, start=1):
                if regex.search(line):
                    fail(f"{path.name}:{number}: padrão proibido '{label}'")

        # nenhuma função exportada pode se chamar send/submit
        for match in re.finditer(r"export\s+(?:async\s+)?function\s+(\w+)", code):
            name = match.group(1)
            if re.search(r"send|submit|enviar", name, re.I):
                fail(f"{path.name}: exporta função de envio '{name}'")

        for match in re.finditer(r"export\s+const\s+(\w+)", code):
            name = match.group(1)
            if re.search(r"send|submit|enviar", name, re.I):
                fail(f"{path.name}: exporta símbolo de envio '{name}'")

    ok(f"{len(files)} módulo(s) de WhatsApp sem caminho de envio")


def check_no_clipboard_read() -> None:
    offenders = []
    for path in sorted(SRC_DIR.rglob("*.js")):
        code = strip_comments(path.read_text(encoding="utf-8"))
        if re.search(r"clipboard\.read|readText\s*\(", code):
            offenders.append(str(path.relative_to(ROOT)))
    if offenders:
        fail(f"leitura de clipboard em: {offenders}")
    else:
        ok("nenhuma leitura de clipboard")


def check_manifest() -> None:
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"manifesto ilegível: {exc}")
        return

    if data.get("name") != "anota.aqui":
        fail(f"nome do add-on inesperado: {data.get('name')!r}")

    permissions = set(data.get("permissions", []))
    if permissions != EXPECTED_PERMISSIONS:
        fail(f"permissões divergentes: {sorted(permissions)}")
    else:
        ok(f"permissões mínimas: {sorted(permissions)}")

    hosts = data.get("host_permissions", [])
    if hosts != EXPECTED_HOSTS:
        fail(f"host_permissions divergentes: {hosts}")
    else:
        ok(f"hosts permitidos: {hosts}")

    leaked = permissions & FORBIDDEN_PERMISSIONS
    if leaked:
        fail(f"permissões proibidas: {sorted(leaked)}")

    blob = json.dumps(data)
    for needle in ("<all_urls>", "cookies", "debugger"):
        if needle in blob:
            fail(f"manifesto contém '{needle}'")

    background = data.get("background", {})
    if background.get("service_worker"):
        fail("MV3 no Firefox usa background.scripts (event page), não service_worker")
    if not background.get("scripts"):
        fail("background.scripts ausente")

    minimum = data.get("browser_specific_settings", {}).get("gecko", {}).get("strict_min_version", "0")
    try:
        if float(minimum) < 128:
            fail(f"strict_min_version {minimum} < 128 (world MAIN e MV3 moderno)")
    except ValueError:
        pass


def main() -> int:
    print("== invariantes ==")
    check_whatsapp_module()
    check_no_clipboard_read()
    check_manifest()

    print()
    if failures:
        print(f"{len(failures)} falha(s)")
        return 1
    print("todos os invariantes mantidos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
