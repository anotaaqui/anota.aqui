"""Leitura do WhatsApp Web via WebDriver BiDi do Firefox.

O Firefox Developer Edition é iniciado com `--remote-debugging-port 9222`.
O companion abre uma sessão BiDi, localiza a aba do WhatsApp e avalia um
extrator no contexto dela. Funciona mesmo com a aba em segundo plano.

Requer `websocket-client`.
"""

from __future__ import annotations

import atexit
import json
import os
import threading
import time
from pathlib import Path
from typing import Any

try:
    import websocket  # type: ignore
except ImportError:  # pragma: no cover - ambiente sem a dependência
    websocket = None

from ..db import open_db, transaction
from ..orders import address_intent
from ..orders import ai as orders_ai
from ..orders import cancel_intent
from ..orders import discount_intent
from ..orders import payment_intent
from . import auto_reply, autosend, composer, inbound, scanner

_ws_lock = threading.RLock()
_active_ws: Any = None
_request_ids = 1000
_stopping = threading.Event()


def _next_request_id() -> int:
    global _request_ids

    with _ws_lock:
        _request_ids += 1
        return _request_ids

EXTRACT_SCRIPT = r"""(() => {
  const main = document.querySelector('#main');
  if (!main) return { contact: { name: '', phone: '' }, messages: [] };

  const header = main.querySelector('header');
  const info = header?.querySelector('[data-testid="conversation-info-header"]') || header;
  const lines = (info?.innerText || '').split('\n').map((line) => line.trim()).filter(Boolean);
  const name = lines[0] || '';

  // O telefone não aparece no cabeçalho. Ele está no modelo da conversa,
  // acessível pelos props do React da linha correspondente na lista.
  const phoneFromRow = (row) => {
    if (!row) return '';
    const key = Object.keys(row).find((item) => item.startsWith('__reactFiber'));
    if (!key) return '';
    let fiber = row[key];
    for (let depth = 0; depth < 6 && fiber; depth++, fiber = fiber.return) {
      const chat = fiber.memoizedProps?.data?.data;
      if (!chat) continue;
      const contact = chat.contact || {};
      const wid = contact.__x_phoneNumber || contact.phoneNumber || chat.__x_phoneNumber;
      const user = wid?.user || String(wid?._serialized || '').split('@')[0];
      if (/^\d{10,15}$/.test(user || '')) return user;
    }
    return '';
  };

  const paneRows = [...document.querySelectorAll('#pane-side [role="row"]')];
  const chatRow =
    (name && paneRows.find((row) => (row.innerText || '').startsWith(name))) ||
    paneRows.find((row) => row.getAttribute('aria-selected') === 'true') ||
    null;
  const phone = phoneFromRow(chatRow);

  const mainRect = main.getBoundingClientRect();
  const mainCenter = mainRect.left + mainRect.width / 2;
  const byKey = new Map();

  // Cada mensagem renderizada carrega data-pre-plain-text no formato
  // "[HH:MM, DD/MM/AAAA] Autor: ". É a data completa, não só o horário.
  for (const node of main.querySelectorAll('[data-pre-plain-text]')) {
    if (node.closest('[data-testid="msg-notification-container"]')) continue;
    if (node.closest('[data-testid="system_message"]')) continue;
    if (node.closest('[data-testid*="quote"]')) continue;

    const holder = node.closest('[data-id]');
    const waId = holder?.getAttribute('data-id') || undefined;
    const bubble = node.closest('[data-testid="msg-container"]') || holder || node;
    const body = (node.innerText || '').replace(/\s+/g, ' ').trim();
    if (!body) continue;

    const pre = node.getAttribute('data-pre-plain-text') || '';
    const match = pre.match(/^\[(\d{1,2}):(\d{2}),\s*(\d{2})\/(\d{2})\/(\d{4})\]/);
    let time;
    let date;
    let sentAt;
    if (match) {
      const hh = match[1].padStart(2, '0');
      const mm = match[2];
      time = `${hh}:${mm}`;
      date = `${match[3]}/${match[4]}/${match[5]}`;
      sentAt = new Date(
        Number(match[5]),
        Number(match[4]) - 1,
        Number(match[3]),
        Number(hh),
        Number(mm),
        0,
        0
      ).getTime();
    }

    const row = node.closest('div[role="row"]');
    let direction = '';
    if (row?.querySelector('[data-testid="tail-out"]') || node.closest('[data-testid="tail-out"]')) {
      direction = 'out';
    } else if (row?.querySelector('[data-testid="tail-in"]') || node.closest('[data-testid="tail-in"]')) {
      direction = 'in';
    }
    if (!direction) {
      const rect = bubble.getBoundingClientRect();
      direction = rect.left + rect.width / 2 > mainCenter ? 'out' : 'in';
    }

    const key = waId || `${direction}|${body}|${sentAt || ''}`;
    if (byKey.has(key)) continue;
    byKey.set(key, {
      wa_id: waId,
      direction,
      body: body.slice(0, 4000),
      author: direction === 'out' ? 'atendente' : name,
      time,
      date,
      sent_at: Number.isFinite(sentAt) ? sentAt : undefined,
    });
  }

  return { contact: { name, phone }, messages: [...byKey.values()].slice(-80) };
})()"""


def _decode(value: Any) -> Any:
    if isinstance(value, dict):
        kind = value.get("type")
        if kind == "object":
            return {key: _decode(item) for key, item in value.get("value", [])}
        if kind == "array":
            return [_decode(item) for item in value.get("value", [])]
        if kind in ("undefined", "null"):
            return None
        return value.get("value")
    return value


def _send(ws: Any, request_id: int, method: str, params: dict[str, Any]) -> dict[str, Any]:
    with _ws_lock:
        ws.send(json.dumps({"id": request_id, "method": method, "params": params}))
        while True:
            data = json.loads(ws.recv())
            if data.get("id") == request_id:
                return data


def _whatsapp_context(ws: Any) -> str | None:
    tree = _send(ws, _next_request_id(), "browsingContext.getTree", {})
    for context in tree.get("result", {}).get("contexts", []):
        if "web.whatsapp.com" in (context.get("url") or ""):
            return context.get("context")
    return None


def _create_whatsapp_context(ws: Any) -> str | None:
    response = _send(
        ws,
        _next_request_id(),
        "browsingContext.create",
        {"type": "tab"},
    )
    context = (response.get("result") or {}).get("context") or response.get("context")
    if not context:
        return None
    _send(
        ws,
        _next_request_id(),
        "browsingContext.navigate",
        {"context": context, "url": "https://web.whatsapp.com/", "wait": "none"},
    )
    return str(context)


def _process_payload(
    db_path: str | Path, payload: dict[str, Any] | None
) -> dict[str, Any] | None:
    if not payload or not payload.get("messages"):
        return None
    conn = open_db(db_path)
    try:
        with transaction(conn):
            result = inbound.ingest(conn, payload)
        if result.get("stored"):
            customer = (result.get("thread") or {}).get("customer") or "contato"
            print(
                f"[whatsapp] {result['stored']} mensagem(ns) de {customer}",
                flush=True,
            )
        if not result.get("thread"):
            return result
        outbound = [
            str(message.get("body") or "")
            for message in payload.get("messages", [])
            if message.get("direction") == "out"
        ]
        new_outbound = [
            str(message.get("body") or "")
            for message in result.get("stored_messages", [])
            if message.get("direction") == "out"
        ]
        new_inbound = [
            str(message.get("body") or "")
            for message in result.get("stored_messages", [])
            if message.get("direction") != "out"
        ]
        if result.get("stored"):
            if new_inbound:
                try:
                    created = orders_ai.auto_create(
                        conn, result["thread"]["id"], new_inbound
                    )
                    if created:
                        print(
                            f"[whatsapp] pedido #{created['number']} criado/atualizado automaticamente",
                            flush=True,
                        )
                except Exception as auto_error:  # noqa: BLE001
                    print(
                        f"[whatsapp] pedido automático: {str(auto_error)[:160]}",
                        flush=True,
                    )
                try:
                    attached = address_intent.apply(
                        conn, result["thread"]["id"], new_inbound
                    )
                    if attached:
                        print(
                            f"[whatsapp] endereço salvo no pedido #{attached['number']}",
                            flush=True,
                        )
                except Exception as address_error:  # noqa: BLE001
                    print(
                        f"[whatsapp] endereço: {str(address_error)[:160]}",
                        flush=True,
                    )
                try:
                    cancelled = cancel_intent.apply(
                        conn, result["thread"]["id"], new_inbound
                    )
                    if cancelled:
                        print(
                            f"[whatsapp] pedido #{cancelled['number']} cancelado pelo cliente",
                            flush=True,
                        )
                except Exception as cancel_error:  # noqa: BLE001
                    print(
                        f"[whatsapp] cancelamento: {str(cancel_error)[:160]}",
                        flush=True,
                    )
            discount = discount_intent.apply(
                conn, result["thread"]["id"], new_outbound
            )
            if discount and discount.get("error"):
                print(
                    f"[whatsapp] desconto: {discount['error']}",
                    flush=True,
                )
            elif discount:
                print(
                    f"[whatsapp] desconto no pedido #{discount['number']}: "
                    f"{discount['previous_total_cents']} -> {discount['total_cents']}",
                    flush=True,
                )
            if new_inbound:
                moved = payment_intent.apply(
                    conn,
                    result["thread"]["id"],
                    new_inbound,
                    outbound[-4:],
                )
                if moved and moved.get("payment") == "pix":
                    print(
                        f"[whatsapp] pedido #{moved['number']} aguardando Pix em rascunho",
                        flush=True,
                    )
                elif moved and moved.get("moved"):
                    print(
                        f"[whatsapp] pedido #{moved['number']} aguardando pagamento",
                        flush=True,
                    )
            auto_reply.schedule(
                db_path,
                result["thread"]["id"],
                result.get("stored_messages", []),
            )
        return result
    finally:
        conn.close()


def _wait_auto_reply(
    db_path: str | Path,
    outcome: dict[str, Any] | None,
    evaluate: Any,
    navigate: Any,
    perform: Any,
    activate: Any,
    open_chat: Any,
    *,
    timeout: float = 30,
) -> None:
    """Mantém a conversa aberta até a resposta automática ser enviada."""
    ids = [
        str(message["id"])
        for message in (outcome or {}).get("stored_messages", [])
        if message.get("direction") != "out" and message.get("id")
    ]
    if not ids:
        return
    deadline = time.time() + timeout
    seen = False
    while time.time() < deadline and not _stopping.is_set():
        composer.process_jobs(
            evaluate,
            navigate,
            perform,
            activate,
            send_key=lambda: autosend.press_enter(perform),
            open_chat=open_chat,
        )
        conn = open_db(db_path)
        try:
            placeholders = ",".join("?" for _ in ids)
            rows = conn.execute(
                f"SELECT status FROM auto_reply_log WHERE message_id IN ({placeholders})",
                ids,
            ).fetchall()
        finally:
            conn.close()
        statuses = [row["status"] for row in rows]
        if statuses:
            seen = True
            if all(status in ("sent", "skipped", "error") for status in statuses):
                return
        elif seen:
            return
        time.sleep(0.4)


def _evaluate(ws: Any, context: str, script: str = EXTRACT_SCRIPT) -> dict[str, Any] | None:
    response = _send(
        ws,
        _next_request_id(),
        "script.evaluate",
        {
            "expression": script,
            "target": {"context": context},
            "awaitPromise": True,
            "resultOwnership": "none",
        },
    )
    if response.get("type") == "error":
        return None
    return _decode(response.get("result", {}).get("result"))


def shutdown() -> None:
    """Encerra a sessão BiDi para não deixar sessão órfã no Firefox."""
    global _active_ws

    _stopping.set()
    composer.mark_reader(False)
    with _ws_lock:
        ws = _active_ws
        _active_ws = None
        if ws is None:
            return
        try:
            _send(ws, _next_request_id(), "session.end", {})
        except Exception:  # noqa: BLE001
            pass
        try:
            ws.close()
        except Exception:  # noqa: BLE001
            pass


atexit.register(shutdown)


def run_forever(db_path: str | Path) -> None:
    global _active_ws

    if websocket is None:
        print("[whatsapp] websocket-client ausente; leitura BiDi desativada", flush=True)
        composer.mark_reader(False)
        return

    port = int(os.environ.get("ANOTA_BIDI_PORT", "9222"))
    url = f"ws://127.0.0.1:{port}/session"
    last_error = ""

    while not _stopping.is_set():
        ws = None
        try:
            ws = websocket.create_connection(url, timeout=15, suppress_origin=True)
            _active_ws = ws
            session = _send(ws, _next_request_id(), "session.new", {"capabilities": {}})
            if session.get("type") == "error":
                message = str(session.get("message") or "sessão BiDi indisponível")
                if message != last_error:
                    print(f"[whatsapp] BiDi: {message}. Reinicie o Firefox pelo atalho.", flush=True)
                    last_error = message
                time.sleep(30)
                continue

            last_error = ""
            composer.mark_reader(True)
            print("[whatsapp] BiDi conectado; lendo e navegando nas conversas", flush=True)
            last_scan = 0.0
            created_context = None
            connected_at = time.time()
            while not _stopping.is_set():
                context = _whatsapp_context(ws) or created_context
                if context is None and time.time() - connected_at > 20:
                    created_context = _create_whatsapp_context(ws)
                    context = created_context
                    if context:
                        print("[whatsapp] aba do WhatsApp Web criada", flush=True)
                        time.sleep(5)
                if context:
                    evaluate = lambda script: _evaluate(ws, context, script)
                    navigate = lambda target: _send(
                        ws,
                        _next_request_id(),
                        "browsingContext.navigate",
                        {"context": context, "url": target, "wait": "none"},
                    )
                    perform = lambda actions: _send(
                        ws,
                        _next_request_id(),
                        "input.performActions",
                        {"context": context, "actions": actions},
                    )
                    activate = lambda: _send(
                        ws,
                        _next_request_id(),
                        "browsingContext.activate",
                        {"context": context},
                    )
                    open_chat = lambda phone, expected_name: scanner.open_by_phone(
                        evaluate, perform, navigate, phone, expected_name
                    )
                    composer.process_jobs(
                        evaluate,
                        navigate,
                        perform,
                        activate,
                        send_key=lambda: autosend.press_enter(perform),
                        open_chat=open_chat,
                    )
                    payload = _evaluate(ws, context)
                    _process_payload(db_path, payload)
                    now = time.time()
                    if now - last_scan >= 6:
                        last_scan = now
                        try:
                            opened = scanner.scan_once(
                                evaluate,
                                navigate,
                                perform,
                                activate,
                                read_payload=lambda: _evaluate(ws, context),
                                handle_payload=lambda item: _process_payload(db_path, item),
                                wait_reply=lambda chat, outcome: _wait_auto_reply(
                                    db_path,
                                    outcome,
                                    evaluate,
                                    navigate,
                                    perform,
                                    activate,
                                    open_chat,
                                ),
                                limit=2,
                            )
                            if opened:
                                print(
                                    f"[whatsapp] {opened} conversa(s) aberta(s) automaticamente",
                                    flush=True,
                                )
                        except Exception as scan_error:  # noqa: BLE001
                            print(
                                f"[whatsapp] varredura: {str(scan_error)[:160]}",
                                flush=True,
                            )
                else:
                    composer.fail_pending("aba do WhatsApp Web não encontrada")
                time.sleep(3)
        except Exception as error:  # noqa: BLE001
            message = str(error)[:160]
            if message != last_error:
                print(f"[whatsapp] BiDi erro: {message}", flush=True)
                last_error = message
            if not _stopping.is_set():
                time.sleep(5)
        finally:
            composer.mark_reader(False)
            if ws is not None:
                try:
                    _send(ws, _next_request_id(), "session.end", {})
                    ws.close()
                except Exception:  # noqa: BLE001
                    pass
            if _active_ws is ws:
                _active_ws = None
