"""Comandas da cozinha: fila, texto e impressão no Windows."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from ..alerts import add as add_alert
from ..db import open_db
from ..ids import uuid7
from ..money import cents_to_brl
from ..orders.address import address_for_order, format_address
from ..paths import resolve_db_path

NEW_STATUSES = ("paid_confirmed", "dispatched", "in_production")
METHOD_LABELS = {"pix_static": "Pix", "cash": "Dinheiro", "card": "Cartão", "stripe": "Cartão"}
MAX_ATTEMPTS = 5


def _now() -> int:
    return int(time.time() * 1000)


def _setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return str(row["value"]) if row is not None else default


def _set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        """INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET
             value = excluded.value, updated_at = excluded.updated_at""",
        (key, value, _now()),
    )


def config(conn: sqlite3.Connection) -> dict[str, Any]:
    try:
        copies = int(_setting(conn, "printing.kitchen_copies", "1") or "1")
    except ValueError:
        copies = 1
    try:
        width = int(_setting(conn, "printing.kitchen_width", "42") or "42")
    except ValueError:
        width = 42
    return {
        "enabled": _setting(conn, "printing.kitchen_enabled", "1") != "0",
        "printer": _setting(conn, "printing.kitchen_printer", "").strip(),
        "copies": max(1, min(copies, 5)),
        "width": max(30, min(width, 80)),
    }


def set_config(
    conn: sqlite3.Connection,
    *,
    printer: str | None = None,
    enabled: bool | None = None,
    copies: int | None = None,
    width: int | None = None,
) -> dict[str, Any]:
    if printer is not None:
        _set_setting(conn, "printing.kitchen_printer", printer.strip())
    if enabled is not None:
        _set_setting(conn, "printing.kitchen_enabled", "1" if enabled else "0")
    if copies is not None:
        _set_setting(conn, "printing.kitchen_copies", str(max(1, min(int(copies), 5))))
    if width is not None:
        _set_setting(conn, "printing.kitchen_width", str(max(30, min(int(width), 80))))
    return config(conn)


def list_printers() -> list[dict[str, Any]]:
    if os.name != "nt":
        return []
    script = (
        "Get-Printer | Select-Object Name,DriverName,PortName,PrinterStatus "
        "| ConvertTo-Json -Compress"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=12,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0 or not result.stdout.strip():
        return []
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        data = [data]
    printers = []
    for item in data:
        name = str(item.get("Name") or "").strip()
        if not name:
            continue
        printers.append(
            {
                "name": name,
                "driver": item.get("DriverName"),
                "port": item.get("PortName"),
                "status": item.get("PrinterStatus"),
            }
        )
    return printers


def _clip(text: str, width: int) -> str:
    return str(text or "")[:width]


def _center(text: str, width: int) -> str:
    return _clip(text, width).center(width)


def _separator(width: int) -> str:
    return "-" * width


def _template(conn: sqlite3.Connection) -> dict[str, Any] | None:
    station = conn.execute(
        """SELECT id FROM stations
           WHERE active = 1 AND kind = 'kitchen'
           ORDER BY sort, name LIMIT 1"""
    ).fetchone()
    if station is None:
        station = conn.execute(
            "SELECT id FROM stations WHERE active = 1 ORDER BY sort, name LIMIT 1"
        ).fetchone()
    if station is None:
        return None
    existing = conn.execute(
        """SELECT * FROM print_templates
           WHERE active = 1 AND station_id = ?
           ORDER BY rowid LIMIT 1""",
        (station["id"],),
    ).fetchone()
    if existing is not None:
        return dict(existing)
    cfg = config(conn)
    template_id = f"tpl_{station['id']}"
    conn.execute(
        """INSERT OR IGNORE INTO print_templates
             (id, name, station_id, width_cols, copies, group_identical,
              show_prices, header, footer, active)
           VALUES (?, 'Cozinha', ?, ?, ?, 1, 0, 'COZINHA', NULL, 1)""",
        (template_id, station["id"], cfg["width"], cfg["copies"]),
    )
    row = conn.execute(
        "SELECT * FROM print_templates WHERE id = ?", (template_id,)
    ).fetchone()
    return dict(row) if row is not None else None


def _payment_label(order: dict[str, Any]) -> str:
    method = METHOD_LABELS.get(order.get("payment_method"), order.get("payment_method") or "")
    if order.get("payment_status") == "confirmed":
        return f"PAGO ({method.upper()})" if method else "PAGO"
    if order.get("payment_method") in ("cash", "card"):
        return f"PAGAR NA ENTREGA ({method.upper()})"
    return "PAGAMENTO PENDENTE"


def _discount_reason(conn: sqlite3.Connection, order_id: str) -> tuple[int, str | None]:
    for event in conn.execute(
        """SELECT meta_json FROM order_events
           WHERE order_id = ? AND meta_json IS NOT NULL
           ORDER BY ts DESC""",
        (order_id,),
    ):
        try:
            meta = json.loads(event["meta_json"])
        except (TypeError, json.JSONDecodeError):
            continue
        if meta.get("adjustment") == "discount":
            return int(meta.get("discount_cents") or 0), meta.get("reason")
    return 0, None


def render_order(conn: sqlite3.Connection, order_id: str) -> str:
    order_row = conn.execute(
        """SELECT o.*, c.name AS customer, c.phone_e164 AS phone
           FROM orders o JOIN customers c ON c.id = o.customer_id
           WHERE o.id = ?""",
        (order_id,),
    ).fetchone()
    if order_row is None:
        raise ValueError("pedido não encontrado")
    order = dict(order_row)
    template = _template(conn)
    width = int(template["width_cols"]) if template else config(conn)["width"]
    items = [
        dict(row)
        for row in conn.execute(
            """SELECT name_snapshot, qty, unit_price_cents, notes
               FROM order_items WHERE order_id = ? ORDER BY created_at""",
            (order_id,),
        )
    ]
    created = datetime.fromtimestamp(int(order["created_at"]) / 1000)
    lines: list[str] = []
    header = (template or {}).get("header") or "COZINHA"
    lines.append(_center(header.upper(), width))
    lines.append(_center(f"PEDIDO #{order['number']}", width))
    lines.append(_center(created.strftime("%d/%m/%Y %H:%M"), width))
    lines.append(_separator(width))
    lines.append(_clip(f"Cliente: {order['customer']}", width))
    if order.get("phone"):
        lines.append(_clip(f"Telefone: {order['phone']}", width))
    address = address_for_order(conn, order_id)
    if address:
        lines.append(_clip("Endereço:", width))
        for address_line in format_address(address).splitlines():
            lines.append(_clip(f"  {address_line}", width))
    elif order.get("status") == "out_for_delivery":
        lines.append(_clip("ENDEREÇO NÃO INFORMADO", width))
    lines.append(_clip(f"Canal: {order.get('channel') or '-'}", width))
    lines.append(_separator(width))

    grouped: dict[tuple[str, str | None, int], int] = {}
    order_keys: list[tuple[str, str | None, int]] = []
    for item in items:
        key = (item["name_snapshot"], item.get("notes"), int(item["unit_price_cents"]))
        if key not in grouped:
            grouped[key] = 0
            order_keys.append(key)
        grouped[key] += int(item["qty"])
    show_prices = bool((template or {}).get("show_prices"))
    for key in order_keys:
        name, notes, price = key
        qty = grouped[key]
        suffix = f" {cents_to_brl(price * qty)}" if show_prices else ""
        lines.append(_clip(f"{qty}x {name}{suffix}", width))
        if notes:
            lines.append(_clip(f"   {notes}", width))
    lines.append(_separator(width))
    lines.append(_clip(f"Total: {cents_to_brl(int(order['total_cents']))}", width))
    lines.append(_clip(_payment_label(order), width))
    discount, reason = _discount_reason(conn, order_id)
    if discount > 0:
        text = f"Desconto: -{cents_to_brl(discount)}"
        if reason:
            text += f" ({reason})"
        lines.append(_clip(text, width))
    if order.get("notes"):
        lines.append(_separator(width))
        for chunk in str(order["notes"]).splitlines():
            lines.append(_clip(chunk, width))
    footer = (template or {}).get("footer")
    if footer:
        lines.append(_separator(width))
        for chunk in str(footer).splitlines():
            lines.append(_clip(chunk, width))
    return "\n".join(lines).rstrip() + "\n"


def enqueue(
    conn: sqlite3.Connection,
    order_id: str,
    *,
    revision: int | None = None,
    reason: str = "new",
) -> dict[str, Any] | None:
    template = _template(conn)
    if template is None:
        return None
    if revision is None:
        revision = 1
        existing = conn.execute(
            """SELECT 1 FROM print_jobs
               WHERE order_id = ? AND station_id = ? AND revision = ?""",
            (order_id, template["station_id"], revision),
        ).fetchone()
        if existing is not None:
            return None
    text = render_order(conn, order_id)
    now = _now()
    job_id = uuid7(now)
    try:
        conn.execute(
            """INSERT INTO print_jobs
                 (id, order_id, station_id, template_id, revision, status,
                  payload_path, preview, error, attempts, created_at, printed_at)
               VALUES (?, ?, ?, ?, ?, 'queued', NULL, ?, NULL, 0, ?, NULL)""",
            (
                job_id,
                order_id,
                template["station_id"],
                template["id"],
                revision,
                text,
                now,
            ),
        )
    except sqlite3.IntegrityError:
        return None
    return get_job(conn, job_id)


def get_job(conn: sqlite3.Connection, job_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM print_jobs WHERE id = ?", (job_id,)).fetchone()
    return dict(row) if row is not None else None


def latest_job(conn: sqlite3.Connection, order_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        """SELECT id, status, revision, created_at, printed_at, error
           FROM print_jobs WHERE order_id = ? ORDER BY revision DESC LIMIT 1""",
        (order_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def _print_windows(printer: str, text: str, copies: int) -> None:
    if os.name != "nt":
        raise RuntimeError("impressão disponível apenas no Windows")
    handle = tempfile.NamedTemporaryFile(
        "w", suffix=".txt", delete=False, encoding="utf-8", newline="\n"
    )
    try:
        handle.write(text)
        path = handle.name
        handle.close()
        safe_path = path.replace("'", "''")
        safe_printer = printer.replace("'", "''")
        script = (
            "$ErrorActionPreference='Stop'; "
            f"$text = Get-Content -LiteralPath '{safe_path}' -Raw -Encoding UTF8; "
            f"for ($i = 0; $i -lt {copies}; $i++) {{ "
            f"$text | Out-Printer -Name '{safe_printer}' }}"
        )
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout or "falha ao imprimir").strip()[:300])
    finally:
        try:
            os.unlink(handle.name)
        except OSError:
            pass


def print_job(
    conn: sqlite3.Connection,
    job_id: str,
    *,
    transport: Callable[[str, str, int], None] | None = None,
) -> dict[str, Any] | None:
    job = get_job(conn, job_id)
    if job is None:
        return None
    if job["status"] == "printed":
        return job
    cfg = config(conn)
    if not cfg["enabled"] or not cfg["printer"]:
        conn.execute(
            "UPDATE print_jobs SET error = ? WHERE id = ?",
            ("impressora da cozinha não configurada", job_id),
        )
        return get_job(conn, job_id)
    text = job.get("preview") or render_order(conn, job["order_id"])
    conn.execute("UPDATE print_jobs SET status = 'printing' WHERE id = ?", (job_id,))
    try:
        (transport or _print_windows)(cfg["printer"], text, cfg["copies"])
    except Exception as error:  # noqa: BLE001
        conn.execute(
            """UPDATE print_jobs
               SET status = 'failed', attempts = attempts + 1, error = ?
               WHERE id = ?""",
            (str(error)[:300], job_id),
        )
    else:
        now = _now()
        conn.execute(
            """UPDATE print_jobs
               SET status = 'printed', printed_at = ?, error = NULL
               WHERE id = ?""",
            (now, job_id),
        )
    return get_job(conn, job_id)


def on_order_new(conn: sqlite3.Connection, order_id: str) -> dict[str, Any] | None:
    order = conn.execute(
        "SELECT number, status, address_pending FROM orders WHERE id = ?", (order_id,)
    ).fetchone()
    if order is None or order["status"] not in NEW_STATUSES:
        return None
    if order["address_pending"]:
        return None
    job = enqueue(conn, order_id)
    if job is None:
        return None
    cfg = config(conn)
    if not cfg["enabled"] or not cfg["printer"]:
        add_alert(
            conn,
            kind="system",
            ref=f"print:no-printer:{order_id}",
            title="Impressora da cozinha",
            body=(
                f"Pedido #{order['number']} aguardando impressora. "
                "Configure a impressora da cozinha em Ajustes."
            ),
            payload={"order_id": order_id, "print_job_id": job["id"]},
        )
    return job


def reprint(conn: sqlite3.Connection, order_id: str) -> dict[str, Any] | None:
    template = _template(conn)
    if template is None:
        return None
    row = conn.execute(
        """SELECT COALESCE(MAX(revision), 0) + 1 AS next
           FROM print_jobs WHERE order_id = ? AND station_id = ?""",
        (order_id, template["station_id"]),
    ).fetchone()
    job = enqueue(conn, order_id, revision=int(row["next"]), reason="reprint")
    if job is None:
        return None
    return print_job(conn, job["id"])


def worker_loop() -> None:
    interval = max(3, int(os.environ.get("ANOTA_PRINT_POLL_SECONDS", "3")))
    while True:
        conn = None
        try:
            conn = open_db(resolve_db_path())
            cfg = config(conn)
            if cfg["enabled"] and cfg["printer"]:
                rows = conn.execute(
                    """SELECT id FROM print_jobs
                       WHERE status IN ('queued', 'failed') AND attempts < ?
                       ORDER BY created_at LIMIT 10""",
                    (MAX_ATTEMPTS,),
                ).fetchall()
                for row in rows:
                    print_job(conn, row["id"])
        except Exception:  # noqa: BLE001
            pass
        finally:
            if conn is not None:
                conn.close()
        time.sleep(interval)
