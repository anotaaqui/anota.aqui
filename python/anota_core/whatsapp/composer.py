"""Preenche o campo de mensagem do WhatsApp Web sem enviar.

O texto é colocado no clipboard do Windows e colado com Ctrl+V via BiDi.
Nenhuma tecla Enter é enviada. O humano revisa e aperta Enter.

A fila é processada pela mesma sessão BiDi usada pela leitura, evitando uma
segunda sessão no Firefox.
"""

from __future__ import annotations

import ctypes
import io
import os
import queue
import re
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Callable

CF_UNICODETEXT = 13
CF_DIB = 8
GMEM_MOVEABLE = 0x0002

INSPECT_SCRIPT = r"""(() => {
  const main = document.querySelector('#main');
  const input = main && main.querySelector('footer [data-testid="conversation-compose-box-input"]');
  const info = main && (main.querySelector('header [data-testid="conversation-info-header"]') || main.querySelector('header'));
  const name = ((info && info.innerText) || '').split('\n').map((line) => line.trim()).filter(Boolean)[0] || '';
  const clean = (value) => String(value || '').replace(/[\u200b-\u200d\ufeff]/g, '').trim();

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
  const rows = [...document.querySelectorAll('#pane-side [role="row"]')];
  const chatRow =
    (name && rows.find((row) => (row.innerText || '').startsWith(name))) ||
    rows.find((row) => row.getAttribute('aria-selected') === 'true') ||
    null;
  const phone = phoneFromRow(chatRow);

  if (input) input.focus();
  return {
    main: !!main,
    composer: !!input,
    name,
    phone,
    text: clean(input && input.innerText),
    active: document.activeElement === input,
    hasFocus: document.hasFocus(),
    media: !!(main && main.querySelector('footer img, footer canvas, footer [data-testid*="media"], footer [data-testid*="image"]'))
  };
})()"""

PASTE_ACTIONS = [
    {
        "type": "key",
        "id": "keyboard",
        "actions": [
            {"type": "keyDown", "value": "\ue009"},
            {"type": "keyDown", "value": "v"},
            {"type": "keyUp", "value": "v"},
            {"type": "keyUp", "value": "\ue009"},
        ],
    }
]


class ComposerError(RuntimeError):
    """Falha ao preencher o campo de mensagem."""


@dataclass
class _Job:
    body: str
    phone: str | None
    expected_name: str | None
    paste_only: bool = False
    image_path: str | None = None
    open_only: bool = False
    auto_send: bool = False
    allow_navigate: bool = True
    done: threading.Event = field(default_factory=threading.Event)
    result: dict[str, Any] | None = None
    error: str | None = None


_JOBS: "queue.Queue[_Job]" = queue.Queue()
_READY = threading.Event()


def mark_reader(ready: bool) -> None:
    if ready:
        _READY.set()
    else:
        _READY.clear()


def is_ready() -> bool:
    return _READY.is_set()


def fail_pending(message: str) -> None:
    while True:
        try:
            job = _JOBS.get_nowait()
        except queue.Empty:
            return
        job.error = message
        job.done.set()


def fill(
    body: str,
    *,
    phone: str | None = None,
    expected_name: str | None = None,
    timeout: float = 45,
) -> dict[str, Any]:
    """Enfileira o preenchimento e espera o resultado da sessão BiDi."""
    text = (body or "").strip()
    if not text:
        raise ComposerError("mensagem vazia")
    if not _READY.is_set():
        raise ComposerError("leitura BiDi offline; abra o Firefox pelo atalho anota.aqui")

    job = _Job(body=text, phone=phone, expected_name=expected_name)
    _JOBS.put(job)
    if not job.done.wait(timeout):
        raise ComposerError("tempo esgotado ao preencher o campo")
    if job.error:
        raise ComposerError(job.error)
    return job.result or {}


def paste(
    *,
    phone: str | None = None,
    expected_name: str | None = None,
    timeout: float = 45,
) -> dict[str, Any]:
    """Envia Ctrl+V na conversa usando o clipboard atual, sem copiar de novo."""
    if not _READY.is_set():
        raise ComposerError("leitura BiDi offline; abra o Firefox pelo atalho anota.aqui")

    job = _Job(body="", phone=phone, expected_name=expected_name, paste_only=True)
    _JOBS.put(job)
    if not job.done.wait(timeout):
        raise ComposerError("tempo esgotado ao colar no campo")
    if job.error:
        raise ComposerError(job.error)
    return job.result or {}


def paste_image(
    image_path: str,
    *,
    phone: str | None = None,
    expected_name: str | None = None,
    timeout: float = 60,
) -> dict[str, Any]:
    """Anexa uma imagem no campo do WhatsApp via clipboard + Ctrl+V."""
    if not _READY.is_set():
        raise ComposerError("leitura BiDi offline; abra o Firefox pelo atalho anota.aqui")
    if not image_path or not os.path.exists(image_path):
        raise ComposerError("imagem do cardápio não encontrada")

    job = _Job(
        body="",
        phone=phone,
        expected_name=expected_name,
        paste_only=True,
        image_path=image_path,
    )
    _JOBS.put(job)
    if not job.done.wait(timeout):
        raise ComposerError("tempo esgotado ao anexar a imagem")
    if job.error:
        raise ComposerError(job.error)
    return job.result or {}


def open_chat(
    *,
    phone: str | None = None,
    expected_name: str | None = None,
    timeout: float = 45,
) -> dict[str, Any]:
    """Abre a conversa no WhatsApp Web sem preencher nada."""
    if not _READY.is_set():
        raise ComposerError("leitura BiDi offline; abra o Firefox pelo atalho anota.aqui")
    job = _Job(body="", phone=phone, expected_name=expected_name, open_only=True)
    _JOBS.put(job)
    if not job.done.wait(timeout):
        raise ComposerError("tempo esgotado ao abrir a conversa")
    if job.error:
        raise ComposerError(job.error)
    return job.result or {}


def auto_reply_job(
    body: str,
    *,
    phone: str | None = None,
    expected_name: str | None = None,
    timeout: float = 60,
) -> dict[str, Any]:
    """Enfileira uma resposta automática; o envio só ocorre com o toggle ligado."""
    text = (body or "").strip()
    if not text:
        raise ComposerError("mensagem vazia")
    if not _READY.is_set():
        raise ComposerError("leitura BiDi offline; abra o Firefox pelo atalho anota.aqui")
    job = _Job(
        body=text,
        phone=phone,
        expected_name=expected_name,
        auto_send=True,
        allow_navigate=True,
    )
    _JOBS.put(job)
    if not job.done.wait(timeout):
        raise ComposerError("tempo esgotado ao enviar a resposta automática")
    if job.error:
        raise ComposerError(job.error)
    return job.result or {}


def update_job(
    body: str,
    *,
    phone: str | None = None,
    expected_name: str | None = None,
    timeout: float = 60,
) -> dict[str, Any]:
    """Envia um aviso de status; pode abrir a conversa do cliente."""
    text = (body or "").strip()
    if not text:
        raise ComposerError("mensagem vazia")
    if not _READY.is_set():
        raise ComposerError("leitura BiDi offline; abra o Firefox pelo atalho anota.aqui")
    job = _Job(
        body=text,
        phone=phone,
        expected_name=expected_name,
        auto_send=True,
        allow_navigate=True,
    )
    _JOBS.put(job)
    if not job.done.wait(timeout):
        raise ComposerError("tempo esgotado ao enviar o aviso")
    if job.error:
        raise ComposerError(job.error)
    return job.result or {}


def process_jobs(
    evaluate: Callable[[str], dict[str, Any] | None],
    navigate: Callable[[str], None],
    perform: Callable[[list[dict[str, Any]]], None],
    activate: Callable[[], None],
    send_key: Callable[[], None] | None = None,
    open_chat: Callable[[str, str | None], dict[str, Any] | None] | None = None,
) -> None:
    """Executa os jobs pendentes na thread que possui a sessão BiDi."""
    while True:
        try:
            job = _JOBS.get_nowait()
        except queue.Empty:
            return
        try:
            job.result = _run(
                job, evaluate, navigate, perform, activate, send_key, open_chat
            )
        except Exception as error:  # noqa: BLE001
            job.error = str(error) or "falha ao preencher o campo"
        finally:
            job.done.set()


def _run(
    job: _Job,
    evaluate: Callable[[str], dict[str, Any] | None],
    navigate: Callable[[str], None],
    perform: Callable[[list[dict[str, Any]]], None],
    activate: Callable[[], None],
    send_key: Callable[[], None] | None = None,
    open_chat: Callable[[str, str | None], dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    _activate(activate)
    digits = _digits(job.phone)
    state = _safe_evaluate(evaluate)
    matched = bool(state and _matches(state, digits, job.expected_name))

    if not state or not state.get("main") or not state.get("composer") or not matched:
        if not job.allow_navigate:
            raise ComposerError("a conversa do cliente não está aberta")
        opened = None
        if open_chat is not None:
            try:
                opened = open_chat(digits, job.expected_name)
            except Exception:  # noqa: BLE001
                opened = None
        if opened and opened.get("main") and _matches(opened, digits, job.expected_name):
            state = opened
        else:
            if len(digits) < 10:
                raise ComposerError("abra a conversa do cliente no WhatsApp Web antes de preencher")
            navigate(f"https://web.whatsapp.com/send?phone={digits}")
            state = _wait_chat(evaluate, digits, job.expected_name)

    if not state or not state.get("main"):
        raise ComposerError("não consegui abrir a conversa no WhatsApp Web")
    if job.open_only:
        if not _matches(state, digits, job.expected_name):
            raise ComposerError("a conversa aberta é outra")
        return {"chat": state.get("name") or "", "opened": True}
    if not state.get("composer"):
        raise ComposerError("campo de mensagem não encontrado")
    if state.get("text"):
        raise ComposerError("o campo já tem texto; limpe antes de preencher")
    if not _matches(state, digits, job.expected_name):
        raise ComposerError("a conversa aberta é outra")

    if job.image_path:
        _set_clipboard_image(job.image_path)
        _activate(activate)
        _safe_evaluate(evaluate)
        perform(PASTE_ACTIONS)
        time.sleep(1.0)
        after = _safe_evaluate(evaluate)
        return {
            "chat": (after or state).get("name") or "",
            "mode": "image",
            "attached": bool(after and after.get("media")),
        }

    after = _paste(evaluate, perform, activate, None if job.paste_only else job.body)
    if not after or not after.get("text"):
        # A aba pode ter perdido o foco entre a inspeção e o Ctrl+V.
        state = _safe_evaluate(evaluate)
        if state and state.get("composer") and not state.get("text"):
            after = _paste(evaluate, perform, activate, None if job.paste_only else job.body)
    if not after or not after.get("text"):
        raise ComposerError("não foi possível preencher o campo; confirme o foco na aba do WhatsApp")

    result = {
        "chat": after.get("name") or state.get("name") or "",
        "text": after.get("text"),
        "chars": len(after.get("text") or ""),
    }
    if job.auto_send:
        if send_key is None:
            raise ComposerError("envio automático indisponível")
        send_key()
        time.sleep(0.8)
        sent_state = _safe_evaluate(evaluate)
        if sent_state and sent_state.get("text"):
            raise ComposerError("não foi possível enviar; o campo ainda tem texto")
        result["sent"] = True
    return result


def _paste(
    evaluate: Callable[[str], dict[str, Any] | None],
    perform: Callable[[list[dict[str, Any]]], None],
    activate: Callable[[], None],
    body: str | None,
) -> dict[str, Any] | None:
    _activate(activate)
    focus = _safe_evaluate(evaluate)
    if focus and not focus.get("active"):
        _activate(activate)
        time.sleep(0.2)
        _safe_evaluate(evaluate)
    if body is not None:
        _set_clipboard(body)
    perform(PASTE_ACTIONS)
    time.sleep(0.8)
    return _safe_evaluate(evaluate)


def _activate(activate: Callable[[], None]) -> None:
    try:
        activate()
    except Exception:  # noqa: BLE001
        pass
    time.sleep(0.15)


def _wait_chat(
    evaluate: Callable[[str], dict[str, Any] | None],
    digits: str,
    expected_name: str | None,
    timeout: float = 20,
) -> dict[str, Any] | None:
    deadline = time.time() + timeout
    state = None
    while time.time() < deadline:
        state = _safe_evaluate(evaluate)
        if state and state.get("main") and state.get("composer") and _matches(state, digits, expected_name):
            return state
        time.sleep(1)
    return state


def _matches(state: dict[str, Any] | None, digits: str, expected_name: str | None) -> bool:
    if not state:
        return False
    state_phone = _digits(state.get("phone"))
    if digits and state_phone:
        return digits == state_phone
    if _same_name(state.get("name"), expected_name):
        return True
    return bool(digits and digits in _digits(state.get("name")))


def _safe_evaluate(evaluate: Callable[[str], dict[str, Any] | None]) -> dict[str, Any] | None:
    try:
        return evaluate(INSPECT_SCRIPT)
    except Exception:  # noqa: BLE001
        return None


def _digits(value: str | None) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    if not raw.startswith("+") and not re.fullmatch(r"[\d\s()\-]+", raw):
        return ""
    digits = re.sub(r"\D", "", raw)
    return digits if 10 <= len(digits) <= 15 else ""


def _norm(value: str | None) -> str:
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _same_name(left: str | None, right: str | None) -> bool:
    a = _norm(left)
    b = _norm(right)
    if not a or not b:
        return False
    return a == b or a.startswith(b) or b.startswith(a)


def _set_clipboard(text: str) -> None:
    if os.name != "nt":
        raise ComposerError("preenchimento automático disponível no Windows")
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]

    data = text.encode("utf-16-le") + b"\x00\x00"
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        raise ComposerError("não foi possível alocar o clipboard")
    pointer = kernel32.GlobalLock(handle)
    if not pointer:
        raise ComposerError("não foi possível travar o clipboard")
    try:
        ctypes.memmove(pointer, data, len(data))
    finally:
        kernel32.GlobalUnlock(handle)

    opened = False
    for _ in range(6):
        if user32.OpenClipboard(None):
            opened = True
            break
        time.sleep(0.1)
    if not opened:
        raise ComposerError("outro programa está usando o clipboard; tente de novo")
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            raise ComposerError("não foi possível escrever no clipboard")
    finally:
        user32.CloseClipboard()


def _set_clipboard_image(path: str) -> None:
    if os.name != "nt":
        raise ComposerError("anexo automático disponível no Windows")
    try:
        from PIL import Image
    except ImportError as error:  # pragma: no cover - dependência opcional
        raise ComposerError("Pillow não instalado; use Baixar imagem") from error

    with Image.open(path) as source:
        image = source.convert("RGB")
        buffer = io.BytesIO()
        image.save(buffer, "BMP")
    data = buffer.getvalue()[14:]  # remove o cabeçalho BITMAPFILEHEADER e mantém o DIB

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]

    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        raise ComposerError("não foi possível alocar a imagem no clipboard")
    pointer = kernel32.GlobalLock(handle)
    if not pointer:
        raise ComposerError("não foi possível travar a imagem no clipboard")
    try:
        ctypes.memmove(pointer, data, len(data))
    finally:
        kernel32.GlobalUnlock(handle)

    opened = False
    for _ in range(6):
        if user32.OpenClipboard(None):
            opened = True
            break
        time.sleep(0.1)
    if not opened:
        raise ComposerError("outro programa está usando o clipboard; tente de novo")
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_DIB, handle):
            raise ComposerError("não foi possível colocar a imagem no clipboard")
    finally:
        user32.CloseClipboard()
