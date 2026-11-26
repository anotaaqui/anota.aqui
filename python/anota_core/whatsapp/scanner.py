"""Navegação automática no WhatsApp Web.

Seleciona a aba do WhatsApp Web, procura conversas com mensagens não lidas,
abre cada uma com ações de ponteiro do BiDi (sem simular envio), lê a conversa e
devolve o foco para a conversa que estava aberta. Nenhuma tecla é enviada por
este módulo; o envio continua restrito a `autosend.py` via resposta automática.
"""

from __future__ import annotations

import json
import time
from typing import Any, Callable

from . import composer

UNREAD_SCRIPT = r"""(() => {
  const phoneFromRow = (row) => {
    if (!row) return '';
    const key = Object.keys(row).find((item) => item.startsWith('__reactFiber'));
    if (!key) return '';
    let fiber = row[key];
    for (let depth = 0; depth < 7 && fiber; depth++, fiber = fiber.return) {
      const chat = fiber.memoizedProps?.data?.data;
      if (!chat) continue;
      const contact = chat.contact || {};
      const wid = contact.__x_phoneNumber || contact.phoneNumber || chat.__x_phoneNumber;
      const user = wid?.user || String(wid?._serialized || '').split('@')[0];
      if (/^\d{10,15}$/.test(user || '')) return user;
    }
    return '';
  };
  const result = [];
  const seen = new Set();
  const width = window.innerWidth;
  const height = window.innerHeight;
  for (const row of document.querySelectorAll('#pane-side [role="row"]')) {
    const badge = row.querySelector(
      '[data-testid="icon-unread-count"], [data-icon="unread-count"], [data-icon="unread"]'
    );
    const label = row.getAttribute('aria-label') || '';
    const text = row.innerText || '';
    if (!(badge || /não lida|nao lida|unread/i.test(label))) continue;
    const name = text.split('\n').map((line) => line.trim()).filter(Boolean)[0] || '';
    const phone = phoneFromRow(row);
    const key = phone || name;
    if (!key || seen.has(key)) continue;
    const rect = row.getBoundingClientRect();
    if (rect.width < 60 || rect.height < 24) continue;
    const x = Math.round(rect.left + Math.min(rect.width / 2, 220));
    const y = Math.round(rect.top + rect.height / 2);
    if (x < 0 || y < 0 || x > width || y > height) continue;
    seen.add(key);
    result.push({ name, phone, x, y });
  }
  return result;
})()"""

FIND_ROW_SCRIPT = r"""(phone, name) => {
  const norm = (value) => String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/gi, '')
    .toLowerCase();
  const phoneFromRow = (row) => {
    if (!row) return '';
    const key = Object.keys(row).find((item) => item.startsWith('__reactFiber'));
    if (!key) return '';
    let fiber = row[key];
    for (let depth = 0; depth < 7 && fiber; depth++, fiber = fiber.return) {
      const chat = fiber.memoizedProps?.data?.data;
      if (!chat) continue;
      const contact = chat.contact || {};
      const wid = contact.__x_phoneNumber || contact.phoneNumber || chat.__x_phoneNumber;
      const user = wid?.user || String(wid?._serialized || '').split('@')[0];
      if (/^\d{10,15}$/.test(user || '')) return user;
    }
    return '';
  };
  const wanted = norm(name);
  let match = null;
  for (const row of document.querySelectorAll('#pane-side [role="row"]')) {
    const rowPhone = phoneFromRow(row);
    const title = (row.innerText || '').split('\n').map((line) => line.trim()).filter(Boolean)[0] || '';
    const rowName = norm(title);
    if (phone && rowPhone === phone) {
      match = row;
      break;
    }
    if (!match && wanted && rowName && (rowName === wanted || rowName.startsWith(wanted) || wanted.startsWith(rowName))) {
      match = row;
    }
  }
  if (!match) return null;
  match.scrollIntoView({ block: 'center' });
  const rect = match.getBoundingClientRect();
  return {
    x: Math.round(rect.left + Math.min(rect.width / 2, 220)),
    y: Math.round(rect.top + rect.height / 2),
    name: (match.innerText || '').split('\n')[0] || '',
  };
}"""

CLICK_ACTIONS = [
    {
        "type": "pointer",
        "id": "mouse",
        "parameters": {"pointerType": "mouse"},
        "actions": [
            {"type": "pointerMove", "x": 0, "y": 0, "origin": "viewport"},
            {"type": "pointerDown", "button": 0},
            {"type": "pointerUp", "button": 0},
        ],
    }
]

_HANDLED: dict[str, float] = {}
_COOLDOWN_SECONDS = 20.0


def unread_chats(evaluate: Callable[[str], Any]) -> list[dict[str, Any]]:
    try:
        data = evaluate(UNREAD_SCRIPT)
    except Exception:  # noqa: BLE001
        return []
    if not isinstance(data, list):
        return []
    chats: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        try:
            x = int(item.get("x"))
            y = int(item.get("y"))
        except (TypeError, ValueError):
            continue
        digits = composer._digits(str(item.get("phone") or ""))
        name = str(item.get("name") or "").strip()
        if not digits and not name:
            continue
        chats.append({"name": name, "phone": digits, "x": x, "y": y})
    return chats


def click_at(perform: Callable[[list[dict[str, Any]]], None], x: int, y: int) -> None:
    actions = json.loads(json.dumps(CLICK_ACTIONS))
    actions[0]["actions"][0]["x"] = int(x)
    actions[0]["actions"][0]["y"] = int(y)
    perform(actions)


def row_position(
    evaluate: Callable[[str], dict[str, Any] | None],
    phone: str,
    name: str | None,
) -> dict[str, Any] | None:
    digits = composer._digits(phone)
    if not digits and not name:
        return None
    script = f"({FIND_ROW_SCRIPT})({json.dumps(digits)}, {json.dumps(name or '')})"
    try:
        data = evaluate(script)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(data, dict) or "x" not in data or "y" not in data:
        return None
    return data


def open_by_phone(
    evaluate: Callable[[str], dict[str, Any] | None],
    perform: Callable[[list[dict[str, Any]]], None],
    navigate: Callable[[str], None],
    phone: str | None,
    name: str | None = None,
    *,
    timeout: float = 14,
) -> dict[str, Any] | None:
    """Abre a conversa clicando na lista e só recorre à URL se necessário."""
    digits = composer._digits(phone)
    state = composer._safe_evaluate(evaluate)
    if state and state.get("main") and composer._matches(state, digits, name):
        return state

    position = row_position(evaluate, digits, name)
    if position is not None:
        try:
            click_at(perform, position["x"], position["y"])
        except Exception:  # noqa: BLE001
            position = None
    if position is not None:
        opened = composer._wait_chat(evaluate, digits, name, timeout=timeout)
        if opened and opened.get("main") and composer._matches(opened, digits, name):
            return opened

    if not digits:
        return None
    navigate(f"https://web.whatsapp.com/send?phone={digits}")
    opened = composer._wait_chat(evaluate, digits, name, timeout=timeout)
    if opened and opened.get("main"):
        return opened
    return None


def _recently_handled(chat: dict[str, Any]) -> bool:
    key = chat.get("phone") or chat.get("name") or ""
    if not key:
        return True
    now = time.time()
    for old_key, stamp in list(_HANDLED.items()):
        if now - stamp > _COOLDOWN_SECONDS:
            _HANDLED.pop(old_key, None)
    return now - _HANDLED.get(key, 0) < _COOLDOWN_SECONDS


def _mark_handled(chat: dict[str, Any]) -> None:
    key = chat.get("phone") or chat.get("name") or ""
    if key:
        _HANDLED[key] = time.time()


def scan_once(
    evaluate: Callable[[str], dict[str, Any] | None],
    navigate: Callable[[str], None],
    perform: Callable[[list[dict[str, Any]]], None],
    activate: Callable[[], None],
    read_payload: Callable[[], dict[str, Any] | None],
    handle_payload: Callable[[dict[str, Any] | None], dict[str, Any] | None],
    *,
    wait_reply: Callable[[dict[str, Any], dict[str, Any] | None], None] | None = None,
    limit: int = 2,
) -> int:
    """Abre as conversas não lidas, processa e restaura a conversa atual."""
    state = composer._safe_evaluate(evaluate)
    if state and state.get("text"):
        return 0

    current_phone = composer._digits(state.get("phone")) if state else ""
    current_name = str(state.get("name") or "").strip() if state else ""
    candidates = [
        chat
        for chat in unread_chats(evaluate)
        if not composer._matches(state, composer._digits(chat.get("phone")), chat.get("name"))
        and not _recently_handled(chat)
    ][: max(1, limit)]
    if not candidates:
        return 0

    try:
        activate()
    except Exception:  # noqa: BLE001
        pass
    time.sleep(0.4)

    opened = 0
    for chat in candidates:
        _mark_handled(chat)
        try:
            click_at(perform, chat["x"], chat["y"])
        except Exception:  # noqa: BLE001
            continue
        loaded = composer._wait_chat(
            evaluate,
            composer._digits(chat.get("phone")),
            chat.get("name"),
            timeout=12,
        )
        if not loaded or not loaded.get("main"):
            continue
        payload = read_payload()
        if not payload or not payload.get("messages"):
            continue
        outcome = handle_payload(payload)
        if wait_reply is not None:
            wait_reply(chat, outcome)
        opened += 1
        time.sleep(0.6)

    if current_phone or current_name:
        open_by_phone(evaluate, perform, navigate, current_phone, current_name, timeout=10)
    return opened
