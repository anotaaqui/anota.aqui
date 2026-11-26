#!/usr/bin/env python3
"""Renderiza comandas ESC/POS e um preview textual de largura fixa.

Princípios:
- o preview é a fonte de verdade do layout; o papel tem que ser idêntico
- largura em colunas é explícita (42 Bematech, 44 Elgin, 48 Epson/POS-80)
- nenhuma dependência externa

Uso:
  python spikes/print/escpos.py --demo
  python spikes/print/escpos.py --order spikes/print/sample_order.json --station cozinha
  python spikes/print/escpos.py --selftest
"""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ESC = b"\x1b"
GS = b"\x1d"

INIT = ESC + b"@"
BOLD_ON = ESC + b"E\x01"
BOLD_OFF = ESC + b"E\x00"
DOUBLE_ON = GS + b"!\x11"
DOUBLE_OFF = GS + b"!\x00"
CUT = GS + b"V\x42\x00"
DRAWER = ESC + b"p\x00\x19\xfa"


def align_cmd(where: str) -> bytes:
    return ESC + b"a" + {"left": b"\x00", "center": b"\x01", "right": b"\x02"}[where]


def feed(n: int = 1) -> bytes:
    return ESC + b"d" + bytes([max(0, min(255, n))])


@dataclass
class Line:
    text: str = ""
    align: str = "left"
    bold: bool = False
    double: bool = False


@dataclass
class Receipt:
    lines: list[Line] = field(default_factory=list)

    def add(self, text: str = "", **kw) -> None:
        self.lines.append(Line(text=text, **kw))


def money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    cents = abs(int(cents))
    return f"{sign}R$ {cents // 100},{cents % 100:02d}"


def _truncate(text: str, width: int) -> str:
    return text if len(text) <= width else text[: max(0, width - 1)] + "…"


def _wrap(text: str, width: int, indent: str = "") -> list[str]:
    if width <= 0:
        return [""]
    words = text.split()
    if not words:
        return [indent]
    out: list[str] = []
    current = indent
    for word in words:
        candidate = f"{current} {word}" if current.strip() else f"{indent}{word}"
        if len(candidate) <= width:
            current = candidate
        else:
            if current.strip():
                out.append(current)
            current = f"{indent}{word}"[:width]
    if current.strip() or not out:
        out.append(current)
    return out


def build_receipt(order: dict, station: str | None = None, cols: int = 48) -> Receipt:
    r = Receipt()
    station_name = (station or order.get("station") or "expedicao").upper()

    r.add("anota.aqui", align="center", bold=True, double=True)
    r.add(f"COMANDA | {station_name}", align="center", bold=True)
    r.add("-" * cols)

    number = order.get("number", "—")
    channel = order.get("channel", "panel")
    r.add(f"Pedido #{number}", bold=True)
    r.add(f"{order.get('created_at_hm', '--:--')} · {channel}")

    customer = order.get("customer", {})
    if customer.get("name"):
        r.add(f"Cliente: {customer['name']}")
    if customer.get("phone"):
        r.add(f"Fone: {customer['phone']}")

    address = customer.get("address")
    if address:
        for part in _wrap(address, cols):
            r.add(part)

    r.add("-" * cols)

    currency = order.get("currency", "BRL")
    assert currency == "BRL", "preview suporta apenas BRL"

    selected = [i for i in order.get("items", []) if station is None or i.get("station") == station]
    if not selected:
        r.add("(sem itens para este setor)", align="center")

    for item in selected:
        qty = item.get("qty", 1)
        name = item.get("name", "item")
        head = f"{qty}x {name}"
        r.add(_truncate(head, cols), bold=True)
        for mod in item.get("modifiers", []):
            mod_name = mod if isinstance(mod, str) else mod.get("name", "")
            r.add(f"   + {mod_name}")
        if item.get("notes"):
            for part in _wrap(f"Obs: {item['notes']}", cols, indent="   "):
                r.add(part)
        if item.get("unit_price_cents") is not None and order.get("show_prices"):
            total = item["unit_price_cents"] * qty
            r.add(money(total), align="right")

    r.add("-" * cols)

    totals = order.get("totals", {})
    if "subtotal_cents" in totals:
        r.add(f"{'Subtotal':<{cols - 12}}{money(totals['subtotal_cents']):>12}")
    if totals.get("delivery_fee_cents"):
        r.add(f"{'Entrega':<{cols - 12}}{money(totals['delivery_fee_cents']):>12}")
    if totals.get("discount_cents"):
        r.add(f"{'Desconto':<{cols - 12}}{money(-totals['discount_cents']):>12}")
    total = totals.get("total_cents")
    if total is not None:
        r.add(f"{'TOTAL':<{cols - 12}}{money(total):>12}", bold=True)

    payment = order.get("payment", {})
    if payment:
        labels = {"pix_static": "PIX", "cash": "DINHEIRO", "card": "CARTAO", "stripe": "STRIPE"}
        method = labels.get(payment.get("method", ""), payment.get("method", "").upper())
        status = "confirmado" if payment.get("confirmed") else "pendente"
        r.add(f"Pagamento: {method} ({status})")

    r.add("-" * cols)
    r.add(f"Impresso {order.get('printed_at_hm', '--:--:--')}", align="center")
    return r


def preview(receipt: Receipt, cols: int = 48) -> str:
    out: list[str] = []
    for line in receipt.lines:
        width = cols // 2 if line.double else cols
        text = _truncate(line.text, width)
        if line.align == "center":
            text = text.center(width)
        elif line.align == "right":
            text = text.rjust(width)
        else:
            text = text.ljust(width)
        out.append(text.rstrip())
    return "\n".join(out)


def encode(receipt: Receipt, cols: int = 48, encoding: str = "cp850") -> bytes:
    payload = bytearray()
    payload += INIT

    def enc(text: str) -> bytes:
        try:
            return text.encode(encoding, "replace")
        except LookupError:
            normalized = unicodedata.normalize("NFKD", text)
            ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
            return ascii_text.encode("ascii", "replace")

    for line in receipt.lines:
        width = cols // 2 if line.double else cols
        text = _truncate(line.text, width)
        if line.align == "center":
            text = text.center(width)
        elif line.align == "right":
            text = text.rjust(width)
        payload += align_cmd(line.align)
        payload += BOLD_ON if line.bold else BOLD_OFF
        payload += DOUBLE_ON if line.double else DOUBLE_OFF
        payload += enc(text)
        payload += b"\n"

    payload += DOUBLE_OFF + BOLD_OFF + feed(3) + CUT
    return bytes(payload)


def render(order: dict, station: str | None, cols: int) -> tuple[Receipt, str, bytes]:
    receipt = build_receipt(order, station=station, cols=cols)
    return receipt, preview(receipt, cols), encode(receipt, cols)


def demo_order() -> dict:
    return {
        "id": "ord_01J0000000000000000000000",
        "number": 1042,
        "channel": "whatsapp",
        "created_at_hm": "14:32",
        "printed_at_hm": "14:32:10",
        "show_prices": False,
        "customer": {
            "name": "Joao Silva",
            "phone": "+55 11 99999-0000",
            "address": "Rua das Palmeiras, 120 - Apto 34 - Jardim Sul",
        },
        "items": [
            {
                "name": "X-Burguer",
                "qty": 2,
                "station": "cozinha",
                "unit_price_cents": 1890,
                "modifiers": ["Cheddar extra", "Bacon"],
                "notes": "sem cebola",
            },
            {
                "name": "Batata grande",
                "qty": 1,
                "station": "cozinha",
                "unit_price_cents": 1200,
                "modifiers": [],
            },
            {
                "name": "Coca-Cola 350ml",
                "qty": 1,
                "station": "bar",
                "unit_price_cents": 700,
                "modifiers": ["Sem gelo"],
            },
        ],
        "totals": {
            "subtotal_cents": 5680,
            "delivery_fee_cents": 500,
            "discount_cents": 0,
            "total_cents": 6180,
        },
        "payment": {"method": "pix_static", "confirmed": True},
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Renderizador ESC/POS com preview")
    parser.add_argument("--order", type=Path)
    parser.add_argument("--station", default=None)
    parser.add_argument("--cols", type=int, default=48)
    parser.add_argument("--out", type=Path, default=Path("out"))
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)

    if not 30 <= args.cols <= 80:
        print("--cols deve estar entre 30 e 80", file=sys.stderr)
        return 2

    order = demo_order()
    if args.order:
        order = json.loads(args.order.read_text(encoding="utf-8"))
    elif not args.demo and not args.selftest:
        print("use --demo, --order ou --selftest", file=sys.stderr)
        return 2

    receipt, text_preview, payload = render(order, args.station, args.cols)

    if args.selftest:
        return run_selftest(order, receipt, text_preview, payload, args.cols)

    args.out.mkdir(parents=True, exist_ok=True)
    bin_path = args.out / "comanda.bin"
    txt_path = args.out / "comanda.txt"
    bin_path.write_bytes(payload)
    txt_path.write_text(text_preview + "\n", encoding="utf-8")

    print(text_preview)
    print()
    print(f"bytes : {bin_path} ({len(payload)} B)")
    print(f"texto : {txt_path}")
    return 0


def run_selftest(order: dict, receipt: Receipt, text_preview: str, payload: bytes, cols: int) -> int:
    # o selftest valida o routing de um setor específico
    receipt, text_preview, payload = render(order, "cozinha", cols)
    failures: list[str] = []

    def check(condition: bool, label: str) -> None:
        if condition:
            print(f"ok    {label}")
        else:
            failures.append(label)
            print(f"FAIL  {label}")

    check(payload.startswith(INIT), "inicia com ESC @")
    check(CUT in payload, "termina com corte (GS V)")
    check(len(payload) > 100, "payload nao vazio")

    widths = [len(line) for line in text_preview.splitlines()]
    check(max(widths) <= cols, f"nenhuma linha excede {cols} colunas (max={max(widths)})")

    joined = text_preview
    check("X-Burguer" in joined, "item principal presente")
    check("Cheddar extra" in joined, "modificador presente")
    check("sem cebola" in joined, "observacao presente")
    check("TOTAL" in joined, "total presente")
    check("R$ 61,80" in joined, "total formatado em BRL")
    check("Coca-Cola" not in joined, "itens de outro setor ficam fora da comanda do setor")

    bar = build_receipt(order, station="bar", cols=cols)
    bar_preview = preview(bar, cols)
    check("Coca-Cola" in bar_preview and "X-Burguer" not in bar_preview, "roteamento por setor")

    if failures:
        print(f"\n{len(failures)} falha(s)")
        return 1
    print("\nselftest ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
