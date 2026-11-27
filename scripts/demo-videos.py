#!/usr/bin/env python3
"""Grava a jornada real do anota.aqui e monta os vídeos da demonstração.

Uma única tomada contínua percorre o console em modo demonstração:

    primeira mensagem -> pedido -> Pix no modal -> cozinha -> entrega -> pós-venda

Dela saem a jornada completa e seis episódios cortados nos marcadores de
capítulo, todos com introdução (ffmpeg) e legendas explicativas.

Pré-requisitos: console em 127.0.0.1:8790 com os dados de scripts/seed-demo.py,
ffmpeg/ffprobe no PATH, Firefox Developer Edition e Pillow + websocket-client.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes
import json
import os
import shutil
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import websocket
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"
FIREFOX = r"C:\Program Files\Firefox Developer Edition\firefox.exe"
BASE_URL = "http://127.0.0.1:8790/?demo=1"
WIDTH = 1360
HEIGHT = 768
FPS = 60
FONT_DIR = Path(r"C:\Windows\Fonts")
WORK = Path(os.environ.get("TEMP", ".")) / "opencode" / "anota-videos"
DESKTOP = Path(os.path.expanduser("~")) / "Desktop"
OUTPUT = DESKTOP / "anota-aqui-videos"
RAW_DIR = OUTPUT / "brutos"
INTRO_DIR = OUTPUT / "intros"
SEGMENT_DIR = WORK / "segmentos"
PROFILE = Path(os.environ["LOCALAPPDATA"]) / "anota.aqui" / "firefox-demo-profile"

MASTER = {
    "slug": "jornada-completa",
    "title": "Jornada completa",
    "subtitle": "Da primeira mensagem à entrega, no console real.",
    "counter": "6 etapas · uma tomada",
}

CHAPTERS = [
    {
        "slug": "01-atendimento-inicial",
        "title": "Atendimento inicial",
        "subtitle": "Do primeiro “boa noite” ao pedido montado.",
        "description": "A conversa chega no WhatsApp, o console reconhece a saudação, envia o cardápio, monta a resposta e organiza o pedido com itens, endereço e total.",
        "scenes": [
            "A primeira mensagem da Marina no WhatsApp.",
            "O cardápio e as respostas no tom da casa.",
            "Itens, quantidades e endereço virando pedido.",
        ],
        "poster_at": 7.5,
    },
    {
        "slug": "02-pedido-e-endereco",
        "title": "Pedido e endereço",
        "subtitle": "Itens, taxa, referência e acesso no mesmo cartão.",
        "description": "O pedido #1043 tem estado, dono e histórico. Itens, observações, taxa de entrega, endereço, ponto de referência e instrução de subida ficam no cartão antes de a cozinha começar.",
        "scenes": [
            "O pedido #1043 na fila com estado e histórico.",
            "Itens, observações, taxa de entrega e total.",
            "Endereço, referência e acesso antes da cozinha.",
        ],
        "poster_at": 5.5,
    },
    {
        "slug": "03-pagamento-automatico",
        "title": "Confirmação de pagamento",
        "subtitle": "Pix recebido no modal, pedido liberado na hora.",
        "description": "O Pix de R$ 33,90 cai na conta do restaurante, a notificação abre o recibo no modal e o pedido #1043 segue liberado para a cozinha.",
        "scenes": [
            "A notificação de Pix recebido no console.",
            "O recibo no modal: valor, pagador e pedido.",
            "O pedido #1043 liberado com pagamento confirmado.",
        ],
        "poster_at": 6.0,
    },
    {
        "slug": "04-cozinha-em-tempo-real",
        "title": "Cozinha em tempo real",
        "subtitle": "Um toque marca pronto e libera a entrega.",
        "description": "O KDS mostra os pedidos por etapa e por tempo. O #1043 sai de “Em preparo” para “Prontos” com um clique, e o cliente é avisado.",
        "scenes": [
            "O painel da cozinha com atrasos destacados.",
            "O pedido #1043 marcado como pronto.",
            "O status muda e o aviso entra na fila.",
        ],
        "poster_at": 4.5,
    },
    {
        "slug": "05-entrega-e-mapa",
        "title": "Entrega e mapa",
        "subtitle": "Despachado, no mapa, com o cliente informado.",
        "description": "O pedido é despachado, o endereço vira ponto no mapa e o cliente acompanha o status de “saiu para entrega” até a porta.",
        "scenes": [
            "O pedido despachado direto do painel.",
            "O filtro “Em andamento” no mapa.",
            "O ponto do #1043 com o status de entrega.",
        ],
        "poster_at": 8.0,
    },
    {
        "slug": "06-pos-venda",
        "title": "Pós-venda",
        "subtitle": "Entregue, com a conversa continuando.",
        "description": "A entrega é concluída no cartão do pedido, o aviso de pós-venda entra na caixa de saída e os temas organizam a fila: produção, entrega e pós-venda.",
        "scenes": [
            "A entrega concluída no pedido #1043.",
            "Os temas da caixa de saída: produção, entrega e pós-venda.",
            "O aviso de pós-venda filtrado, pronto para revisar.",
        ],
        "poster_at": 5.0,
    },
]


def log(message: str) -> None:
    print(f"[videos] {message}", flush=True)


def run(cmd: list[str], *, cwd: Path | None = None) -> None:
    subprocess.run(cmd, cwd=str(cwd) if cwd else None, check=True)


def ffmpeg(args: list[str], *, cwd: Path | None = None) -> None:
    run([FFMPEG, "-hide_banner", "-loglevel", "warning", "-y", *args], cwd=cwd)


def prepare() -> None:
    for path in (WORK, OUTPUT, RAW_DIR, INTRO_DIR, SEGMENT_DIR):
        path.mkdir(parents=True, exist_ok=True)
    for font in ("georgia.ttf", "segoeui.ttf", "seguisb.ttf", "segoeuib.ttf"):
        source = FONT_DIR / font
        if source.exists():
            shutil.copy2(source, WORK / font)
    make_logo(WORK / "logo.png")


def make_logo(path: Path) -> None:
    image = Image.new("RGBA", (320, 320), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((8, 8, 312, 312), radius=76, fill=(247, 243, 234, 255))
    draw.rounded_rectangle((78, 88, 242, 104), radius=8, fill=(22, 20, 15, 255))
    draw.rounded_rectangle((78, 140, 206, 156), radius=8, fill=(22, 20, 15, 210))
    draw.rounded_rectangle((78, 192, 166, 208), radius=8, fill=(22, 20, 15, 120))
    draw.ellipse((216, 206, 264, 254), fill=(196, 68, 42, 255))
    image.save(path)


def text_file(name: str, text: str) -> str:
    path = WORK / name
    path.write_text(text, encoding="utf-8")
    return name


def make_intro(theme: dict, counter_text: str, duration: float = 3.0) -> Path:
    title = text_file(f"title-{theme['slug']}.txt", theme["title"])
    subtitle = text_file(f"subtitle-{theme['slug']}.txt", theme["subtitle"])
    slogan_one = text_file("slogan1.txt", "O restaurante inteiro em um console.")
    slogan_two = text_file("slogan2.txt", "É grátis e sempre será.")
    kicker = text_file("kicker.txt", "SÉRIE DE VÍDEOS · DEMONSTRAÇÃO")
    counter = text_file(f"counter-{theme['slug']}.txt", counter_text)
    wordmark = text_file("wordmark.txt", "anota.aqui")
    footer = text_file("footer.txt", "local-first · sem servidor central · código aberto")
    accent = text_file("accent.txt", "ANOTA.AQUI")

    title_size = 58 if len(theme["title"]) <= 24 else 52
    subtitle_y = 352 if len(theme["title"]) <= 24 else 408
    fade_out = duration - 0.35

    filter_complex = (
        f"[1:v]scale=80:80[logo];"
        f"[0:v]"
        f"drawgrid=width=68:height=68:thickness=1:color=0x2a261e@0.42,"
        f"drawbox=x=1006:y=0:w=1:h=768:color=0xc4442a@0.22:t=fill,"
        f"drawbox=x=88:y=196:w=52:h=4:color=0xc4442a:t=fill,"
        f"drawtext=fontfile=seguisb.ttf:textfile={kicker}:fontcolor=0xc4442a:fontsize=16:x=190:y=112,"
        f"drawtext=fontfile=georgia.ttf:textfile={wordmark}:fontcolor=0xf7f3ea:fontsize=34:x=190:y=68,"
        f"drawtext=fontfile=segoeui.ttf:textfile={counter}:fontcolor=0x8a8274:fontsize=16:x=w-tw-88:y=92,"
        f"drawtext=fontfile=georgia.ttf:textfile={title}:fontcolor=0xf7f3ea:fontsize={title_size}:"
        f"line_spacing=14:x=88:y=236,"
        f"drawtext=fontfile=segoeui.ttf:textfile={subtitle}:fontcolor=0xb9b0a0:fontsize=23:"
        f"line_spacing=10:x=88:y={subtitle_y},"
        f"drawtext=fontfile=seguisb.ttf:textfile={slogan_one}:fontcolor=0xf7f3ea:fontsize=20:"
        f"x=88:y=520,"
        f"drawtext=fontfile=seguisb.ttf:textfile={slogan_two}:fontcolor=0xf7f3ea:fontsize=20:"
        f"x=88:y=550,"
        f"drawtext=fontfile=segoeui.ttf:textfile={footer}:fontcolor=0x8a8274:fontsize=13:x=88:y=688,"
        f"drawtext=fontfile=seguisb.ttf:textfile={accent}:fontcolor=0x8a8274:fontsize=12:"
        f"x=w-tw-88:y=688"
        f"[base];[base][logo]overlay=88:64,"
        f"fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out:.2f}:d=0.35,format=yuv420p[v]"
    )
    output = INTRO_DIR / f"{theme['slug']}-intro.mp4"
    ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x14120e:s={WIDTH}x{HEIGHT}:r={FPS}:d={duration}",
            "-loop",
            "1",
            "-i",
            str(WORK / "logo.png"),
            "-filter_complex",
            filter_complex,
            "-map",
            "[v]",
            "-t",
            str(duration),
            "-r",
            str(FPS),
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(output),
        ],
        cwd=WORK,
    )
    return output


class Bidi:
    def __init__(self, port: int = 9223) -> None:
        self.ws = websocket.create_connection(
            f"ws://127.0.0.1:{port}/session", timeout=25, suppress_origin=True
        )
        self.request_id = 0
        self.send("session.new", {"capabilities": {}})
        context = None
        for _ in range(30):
            tree = self.send("browsingContext.getTree", {})
            for item in tree.get("result", {}).get("contexts", []):
                if "127.0.0.1:8790" in (item.get("url") or ""):
                    context = item.get("context")
                    break
            if context:
                break
            time.sleep(0.5)
        if not context:
            raise RuntimeError("aba do console não encontrada no Firefox")
        self.context = context

    def send(self, method: str, params: dict) -> dict:
        self.request_id += 1
        self.ws.send(
            json.dumps({"id": self.request_id, "method": method, "params": params})
        )
        while True:
            data = json.loads(self.ws.recv())
            if data.get("id") == self.request_id:
                return data

    def evaluate(self, script: str):
        response = self.send(
            "script.evaluate",
            {
                "expression": script,
                "target": {"context": self.context},
                "awaitPromise": True,
                "resultOwnership": "none",
            },
        )
        if response.get("type") == "error":
            return None
        return decode(response.get("result", {}).get("result"))

    def close(self) -> None:
        try:
            self.send("session.end", {})
        except Exception:
            pass
        try:
            self.ws.close()
        except Exception:
            pass


def decode(value):
    if isinstance(value, dict):
        kind = value.get("type")
        if kind == "object":
            return {key: decode(item) for key, item in value.get("value", [])}
        if kind == "array":
            return [decode(item) for item in value.get("value", [])]
        if kind in ("undefined", "null"):
            return None
        return value.get("value")
    return value


def port_open(port: int) -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.25)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def find_kiosk():
    user32 = ctypes.windll.user32
    found: list[tuple[int, int]] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def callback(hwnd, _):
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        title = buffer.value
        if "anota.aqui" in title and "Firefox" in title:
            rect = ctypes.wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            found.append((hwnd, (rect.right - rect.left) * (rect.bottom - rect.top)))
        return True

    user32.EnumWindows(callback, 0)
    if not found:
        return None
    found.sort(key=lambda item: item[1], reverse=True)
    return found[0][0]


def ensure_kiosk() -> int:
    hwnd = find_kiosk()
    if not hwnd:
        raise RuntimeError("janela do console não encontrada no Firefox")
    user32 = ctypes.windll.user32
    user32.SetWindowPos.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    user32.SetWindowPos.restype = ctypes.c_bool
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    user32.SetWindowPos(
        hwnd, ctypes.c_void_p(-1), 0, 0, WIDTH, HEIGHT, 0x0040
    )
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.9)
    rect = ctypes.wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    log(
        f"kiosk {rect.right - rect.left}x{rect.bottom - rect.top} "
        f"em {rect.left},{rect.top}"
    )
    return hwnd


def release_kiosk(hwnd: int | None) -> None:
    if not hwnd:
        return
    user32 = ctypes.windll.user32
    user32.SetWindowPos(
        hwnd, ctypes.c_void_p(-2), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010
    )


def ensure_firefox() -> None:
    if port_open(9223):
        ensure_kiosk()
        return
    PROFILE.mkdir(parents=True, exist_ok=True)
    prefs = (
        'user_pref("browser.shell.checkDefaultBrowser", false);\n'
        'user_pref("browser.startup.homepage_override.mstone", "ignore");\n'
        'user_pref("browser.aboutwelcome.enabled", false);\n'
        'user_pref("browser.startup.page", 0);\n'
        'user_pref("browser.sessionstore.resume_from_crash", false);\n'
        'user_pref("browser.tabs.warnOnClose", false);\n'
        'user_pref("browser.fullscreen.autohide", true);\n'
        'user_pref("toolkit.telemetry.enabled", false);\n'
        'user_pref("datareporting.policy.dataSubmissionEnabled", false);\n'
        'user_pref("layout.css.devPixelsPerPx", "1.0");\n'
        'user_pref("ui.systemUsesDarkTheme", 1);\n'
    )
    (PROFILE / "user.js").write_text(prefs, encoding="ascii")
    subprocess.Popen(
        [
            FIREFOX,
            "-profile",
            str(PROFILE),
            "-no-remote",
            "--remote-debugging-port",
            "9223",
            "--kiosk",
            f"{BASE_URL}&take=0#/overview",
        ]
    )
    for _ in range(60):
        if port_open(9223):
            time.sleep(5)
            ensure_kiosk()
            return
        time.sleep(0.5)
    raise RuntimeError("Firefox de demonstração não abriu na porta 9223")


def wait_console(driver: Bidi) -> None:
    for _ in range(40):
        ready = driver.evaluate(
            "(() => { const view = document.querySelector('#view');"
            " return !!(view && view.innerText && !document.querySelector('.skeleton')); })()"
        )
        if ready:
            return
        time.sleep(0.5)
    raise RuntimeError("console não carregou")


def fresh_load(driver: Bidi) -> None:
    stamp = int(time.time())
    url = f"{BASE_URL}&take={stamp}#/overview"
    driver.evaluate("location.href = " + json.dumps(url) + "; true")
    time.sleep(3.0)
    wait_console(driver)
    time.sleep(0.8)


def navigate(driver: Bidi, view: str, wait: float = 1.4) -> None:
    driver.evaluate(f"location.hash = '#/{view}'; true")
    time.sleep(wait)


def wait_for(driver: Bidi, expression: str, timeout: float = 4.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if driver.evaluate(f"!!({expression})"):
            return True
        time.sleep(0.15)
    return False


def find_point(
    driver: Bidi,
    selector: str,
    text: str | None = None,
    within: tuple[str, str] | None = None,
) -> dict | None:
    scope_sel = json.dumps(within[0]) if within else "null"
    scope_txt = json.dumps(within[1]) if within else "null"
    script = (
        "(async () => {"
        f" const scopeSel = {scope_sel};"
        f" const scopeTxt = {scope_txt};"
        f" const sel = {json.dumps(selector)};"
        f" const wanted = {json.dumps(text)};"
        " let root = document;"
        " if (scopeSel) {"
        "  const scope = [...document.querySelectorAll(scopeSel)]"
        "   .find((node) => (node.innerText || '').includes(scopeTxt));"
        "  if (!scope) return null;"
        "  root = scope;"
        " }"
        " const nodes = [...root.querySelectorAll(sel)];"
        " const el = wanted === null"
        "  ? nodes[0]"
        "  : nodes.find((node) => (node.innerText || '').includes(wanted));"
        " if (!el) return null;"
        " el.scrollIntoView({ block: 'center', inline: 'center' });"
        " await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));"
        " const rect = el.getBoundingClientRect();"
        " if (!rect.width || !rect.height) return null;"
        " return { x: Math.round(rect.left + rect.width / 2),"
        "          y: Math.round(rect.top + rect.height / 2) };"
        "})()"
    )
    return driver.evaluate(script)


def move_cursor(x: int, y: int, duration: float = 0.45) -> None:
    user32 = ctypes.windll.user32
    point = ctypes.wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    sx, sy = point.x, point.y
    distance = max(abs(x - sx), abs(y - sy))
    steps = max(6, min(40, int(duration * 60)))
    for index in range(1, steps + 1):
        t = index / steps
        ease = 1 - (1 - t) ** 3
        user32.SetCursorPos(
            int(sx + (x - sx) * ease), int(sy + (y - sy) * ease)
        )
        time.sleep(duration / steps)
    user32.SetCursorPos(int(x), int(y))


def mouse_click(driver: Bidi, x: int, y: int) -> None:
    move_cursor(x, y, 0.5)
    time.sleep(0.18)
    user32 = ctypes.windll.user32
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.06)
    user32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.35)


def js_click(
    driver: Bidi,
    selector: str,
    text: str | None = None,
    within: tuple[str, str] | None = None,
) -> bool:
    scope_sel = json.dumps(within[0]) if within else "null"
    scope_txt = json.dumps(within[1]) if within else "null"
    script = (
        "(async () => {"
        f" const scopeSel = {scope_sel};"
        f" const scopeTxt = {scope_txt};"
        f" const sel = {json.dumps(selector)};"
        f" const wanted = {json.dumps(text)};"
        " let root = document;"
        " if (scopeSel) {"
        "  const scope = [...document.querySelectorAll(scopeSel)]"
        "   .find((node) => (node.innerText || '').includes(scopeTxt));"
        "  if (!scope) return false;"
        "  root = scope;"
        " }"
        " const nodes = [...root.querySelectorAll(sel)];"
        " const el = wanted === null"
        "  ? nodes[0]"
        "  : nodes.find((node) => (node.innerText || '').includes(wanted));"
        " if (!el) return false;"
        " el.click();"
        " return true;"
        "})()"
    )
    return bool(driver.evaluate(script))


def click(
    driver: Bidi,
    selector: str,
    text: str | None = None,
    expect: str | None = None,
    within: tuple[str, str] | None = None,
    timeout: float = 4.0,
    label: str = "",
    js_only: bool = True,
) -> bool:
    if js_only:
        point = find_point(driver, selector, text, within)
        if point:
            move_cursor(point["x"], point["y"], 0.45)
            time.sleep(0.2)
        if js_click(driver, selector, text, within):
            time.sleep(0.4)
            if expect is None or wait_for(driver, expect, timeout):
                return True
        log(f"AVISO: clique JS sem confirmação em {label or text or selector}")
        return False
    for attempt in range(2):
        point = find_point(driver, selector, text, within)
        if point:
            mouse_click(driver, point["x"], point["y"])
            if expect is None or wait_for(driver, expect, timeout):
                return True
            log(f"clique sem confirmação: {label or text or selector} (tentativa {attempt + 1})")
        time.sleep(0.3)
    if js_click(driver, selector, text, within):
        time.sleep(0.4)
        if expect is None or wait_for(driver, expect, timeout):
            log(f"clique resolvido por JS: {label or text or selector}")
            return True
    log(f"AVISO: não consegui clicar em {label or text or selector}")
    return False


def scroll_smooth(driver: Bidi, selector: str, duration_ms: int, to_ratio: float = 1.0) -> None:
    driver.evaluate(
        "(() => {"
        f" const el = document.querySelector({json.dumps(selector)});"
        " if (!el) return false;"
        " const start = performance.now();"
        f" const duration = {int(duration_ms)};"
        f" const ratio = {float(to_ratio)};"
        " const initial = el.scrollTop;"
        " const tick = () => {"
        "  const t = Math.min(1, (performance.now() - start) / duration);"
        "  const ease = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;"
        "  const max = Math.max(0, el.scrollHeight - el.clientHeight);"
        "  el.scrollTop = initial + (max * ratio - initial) * ease;"
        "  if (t < 1) requestAnimationFrame(tick);"
        " };"
        " requestAnimationFrame(tick);"
        " return true;"
        " })()"
    )


class Journey:
    def __init__(self, driver: Bidi, started: float) -> None:
        self.driver = driver
        self.started = started
        self.chapters: list[dict] = []
        self.captions: list[dict] = []

    def now(self) -> float:
        return max(0.0, time.time() - self.started)

    def chapter(self, slug: str) -> None:
        self.chapters.append({"slug": slug, "at": round(self.now(), 2)})
        log(f"capítulo {slug} em {self.now():.1f}s")

    def say(self, text: str) -> None:
        now = self.now()
        if self.captions and self.captions[-1]["end"] is None:
            self.captions[-1]["end"] = now
        self.captions.append({"start": round(now + 0.1, 2), "end": None, "text": text})

    def finish(self) -> float:
        now = self.now()
        if self.captions and self.captions[-1]["end"] is None:
            self.captions[-1]["end"] = round(now, 2)
        return now


def journey(driver: Bidi, j: Journey) -> None:
    # 01 — atendimento: da primeira mensagem ao pedido montado
    navigate(driver, "messages", 1.4)
    j.chapter("01-atendimento-inicial")
    click(driver, '[data-action="wa-mode"][data-mode="inbox"]', label="aba Conversas")
    click(
        driver,
        '[data-action="wa-thread"]',
        "Marina",
        label="conversa da Marina",
    )
    driver.evaluate(
        "(() => { const m = document.querySelector('.wa-messages');"
        " if (!m) return false;"
        " m.scrollTop = 0;"
        " const box = m.closest('.card') || m;"
        " box.scrollIntoView({ block: 'start' });"
        " window.scrollBy(0, -84);"
        " return true; })()"
    )
    time.sleep(1.0)
    j.say("A cliente escreve no WhatsApp: “Boa noite! Vocês estão abertos?”")
    time.sleep(2.2)
    j.say("O console lê a conversa, responde no tom da casa e envia o cardápio.")
    scroll_smooth(driver, ".wa-messages", 5200, 0.55)
    time.sleep(4.2)
    j.say("Itens, quantidades e endereço viram um pedido com total.")
    scroll_smooth(driver, ".wa-messages", 2400, 1.0)
    time.sleep(2.6)
    j.say("O assistente monta a resposta com o cardápio.")
    click(
        driver,
        '[data-action="wa-menu"]',
        expect="document.querySelector('.wa-suggest')",
        label="montar cardápio",
    )
    time.sleep(1.4)
    driver.evaluate(
        "(() => { const el = document.querySelector('.wa-suggest');"
        " if (!el) return false;"
        " el.scrollIntoView({ block: 'start' });"
        " window.scrollBy(0, -84);"
        " return true; })()"
    )
    time.sleep(4.0)

    # 02 — pedido e endereço
    driver.evaluate("window.scrollTo(0, 0); true")
    time.sleep(0.4)
    navigate(driver, "orders", 1.3)
    j.chapter("02-pedido-e-endereco")
    j.say("O pedido #1043 entra na fila com estado, dono e histórico.")
    click(
        driver,
        '[data-action="open-order"]',
        "#1043",
        expect="document.querySelector('.drawer:not([hidden])')",
        label="pedido #1043",
    )
    time.sleep(1.0)
    scroll_smooth(driver, ".drawer-body", 3000, 0.55)
    time.sleep(2.8)
    j.say("Itens, observações, taxa de entrega e total.")
    time.sleep(1.6)
    j.say("Endereço, ponto de referência e instrução de subida.")
    scroll_smooth(driver, ".drawer-body", 2400, 1.0)
    time.sleep(2.8)

    # 03 — pagamento: Pix chega no modal
    driver.evaluate("document.querySelector('[data-action=\"close-drawer\"]')?.click(); true")
    time.sleep(0.5)
    navigate(driver, "overview", 1.2)
    j.chapter("03-pagamento-automatico")
    j.say("O Pix de R$ 33,90 cai na conta do restaurante.")
    click(
        driver,
        '[data-action="notifications"]',
        expect="document.querySelector('[data-action=\"notif-open\"]')",
        label="notificações",
    )
    time.sleep(0.7)
    click(
        driver,
        '[data-action="notif-open"]',
        "Pix recebido",
        expect="document.querySelector('#modal-overlay:not([hidden])')",
        label="notificação do Pix",
    )
    time.sleep(1.0)
    j.say("A notificação abre o recibo no console, com o pedido vinculado.")
    scroll_smooth(driver, "#modal-overlay .modal-body", 2200, 0.55)
    time.sleep(4.4)
    j.say("Pagamento confirmado: a cozinha é liberada.")
    click(driver, '[data-action="modal-confirm"]', label="fechar recibo")
    time.sleep(0.5)
    click(driver, '[data-action="notif-close"]', label="fechar notificações", js_only=True)
    time.sleep(0.4)
    navigate(driver, "orders", 1.2)
    click(
        driver,
        '[data-action="open-order"]',
        "#1043",
        expect="document.querySelector('.drawer:not([hidden])')",
        label="pedido pago",
    )
    time.sleep(0.9)
    scroll_smooth(driver, ".drawer-body", 1500, 0.35)
    time.sleep(2.4)

    # 04 — cozinha: marcar pronto
    driver.evaluate("document.querySelector('[data-action=\"close-drawer\"]')?.click(); true")
    time.sleep(0.4)
    navigate(driver, "kitchen", 1.4)
    j.chapter("04-cozinha-em-tempo-real")
    j.say("A cozinha recebe o pedido com os mesmos itens e observações.")
    time.sleep(2.4)
    j.say("Um toque marca como pronto.")
    click(
        driver,
        '[data-action="transition"]',
        "Marcar pronto",
        within=(".ticket", "#1043"),
        expect="[...document.querySelectorAll('.toast')].some((n) => n.innerText.includes('Pedido pronto'))",
        label="marcar pronto #1043",
    )
    time.sleep(2.6)

    # 05 — entrega: despachar e mapa
    j.chapter("05-entrega-e-mapa")
    j.say("Pronto vira rota: o pedido é despachado.")
    click(
        driver,
        '[data-action="transition"]',
        "Despachar",
        within=(".ticket", "#1043"),
        expect="[...document.querySelectorAll('.toast')].some((n) => n.innerText.includes('despachado'))",
        label="despachar #1043",
    )
    time.sleep(1.8)
    navigate(driver, "map", 1.6)
    j.say("O endereço vira ponto no mapa.")
    click(
        driver,
        '[data-action="map-filter"][data-filter="progress"]',
        expect="document.querySelectorAll('.leaflet-overlay-pane path').length === 2",
        label="filtro Em andamento",
    )
    time.sleep(1.0)
    open_map_order(driver, "#1043")
    j.say("“Saiu para entrega”: o cliente acompanha o status até a porta.")
    time.sleep(3.4)
    click(
        driver,
        ".leaflet-popup [data-action=\"open-order\"]",
        expect="document.querySelector('.drawer:not([hidden])')",
        label="abrir pedido no mapa",
        js_only=True,
    )
    time.sleep(0.9)
    scroll_smooth(driver, ".drawer-body", 1200, 0.5)
    time.sleep(2.4)

    # 06 — entrega concluída e pós-venda
    j.chapter("06-pos-venda")
    j.say("Entrega concluída: o pedido vira histórico.")
    click(
        driver,
        ".drawer [data-action=\"transition\"]",
        "Marcar entregue",
        expect="[...document.querySelectorAll('.toast')].some((n) => n.innerText.includes('pós-venda'))",
        label="marcar entregue #1043",
        js_only=True,
    )
    time.sleep(2.0)
    driver.evaluate("document.querySelector('[data-action=\"close-drawer\"]')?.click(); true")
    time.sleep(0.5)
    navigate(driver, "messages", 1.3)
    driver.evaluate("window.scrollTo(0, 0); true")
    time.sleep(0.3)
    j.say("O pós-venda entra na caixa de saída, pronto para enviar.")
    click(
        driver,
        '[data-action="wa-mode"][data-mode="outbox"]',
        expect="document.querySelector('#view').innerText.includes('Como foi a experiência')",
        label="caixa de saída",
    )
    time.sleep(1.6)
    j.say("Cada aviso entra em um tema: produção, entrega e pós-venda.")
    click(
        driver,
        '[data-action="msg-tab"]',
        "Produção",
        expect="document.querySelector('#view').innerText.includes('entrou em preparo')",
        label="tema Produção",
    )
    time.sleep(1.7)
    click(
        driver,
        '[data-action="msg-tab"]',
        "Entrega",
        expect="document.querySelector('#view').innerText.includes('saiu para entrega')",
        label="tema Entrega",
    )
    time.sleep(1.7)
    j.say("O pós-venda fica separado, pronto para revisar e enviar.")
    click(
        driver,
        '[data-action="msg-tab"]',
        "Pós-venda",
        expect="document.querySelector('#view').innerText.includes('Como foi a experiência')",
        label="tema Pós-venda",
    )
    time.sleep(2.4)
    j.say("A conversa continua com a cliente — sem planilha no meio.")
    time.sleep(2.2)


def open_map_order(driver: Bidi, number: str) -> bool:
    count = driver.evaluate(
        "document.querySelectorAll('.leaflet-overlay-pane path').length"
    ) or 0
    for index in range(int(count)):
        point = driver.evaluate(
            "(() => {"
            f" const p = document.querySelectorAll('.leaflet-overlay-pane path')[{index}];"
            " if (!p) return null;"
            " const r = p.getBoundingClientRect();"
            " return { x: Math.round(r.left + r.width / 2),"
            "          y: Math.round(r.top + r.height / 2) };"
            "})()"
        )
        if not point:
            continue
        mouse_click(driver, point["x"], point["y"])
        time.sleep(0.6)
        text = driver.evaluate(
            "document.querySelector('.leaflet-popup')?.innerText || ''"
        ) or ""
        if number in text:
            return True
        driver.evaluate(
            "document.querySelector('.leaflet-popup-close-button')?.click(); true"
        )
        time.sleep(0.3)
    log(f"AVISO: pedido {number} não encontrado no mapa")
    return False


def record(driver: Bidi) -> tuple[Path, Journey]:
    hwnd = ensure_kiosk()
    raw = RAW_DIR / "jornada-completa-bruto.mp4"
    process = subprocess.Popen(
        [
            FFMPEG,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "gdigrab",
            "-framerate",
            str(FPS),
            "-draw_mouse",
            "1",
            "-offset_x",
            "0",
            "-offset_y",
            "0",
            "-video_size",
            f"{WIDTH}x{HEIGHT}",
            "-i",
            "desktop",
            "-t",
            "120",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(raw),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    started = time.time()
    time.sleep(1.4)
    record_j = Journey(driver, started)
    try:
        journey(driver, record_j)
    finally:
        elapsed = record_j.finish()
        log(f"tomada terminou em {elapsed:.1f}s")
        try:
            if process.stdin:
                process.stdin.write(b"q")
                process.stdin.flush()
        except Exception:
            pass
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
        time.sleep(0.5)
        release_kiosk(hwnd)
    return raw, record_j


def probe(path: Path) -> dict:
    result = subprocess.run(
        [
            FFPROBE,
            "-v",
            "error",
            "-show_entries",
            "stream=width,height,r_frame_rate:format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return {}
    return json.loads(result.stdout or "{}")


def raw_duration(path: Path) -> float:
    info = probe(path)
    return float(info.get("format", {}).get("duration") or 0)


def chapter_tag(caption: dict, marks: list[dict]) -> str:
    index = 0
    for position, mark in enumerate(marks):
        if mark["at"] <= caption["start"] + 0.01:
            index = position
    chapter = CHAPTERS[min(index, len(CHAPTERS) - 1)]
    return f"{index + 1:02d} · {chapter['title'].upper()}"


def make_bubble(text: str, tag: str, index: int) -> tuple[Path, int]:
    tag_font = ImageFont.truetype(str(WORK / "seguisb.ttf"), 11)
    text_font = ImageFont.truetype(str(WORK / "segoeui.ttf"), 18)
    lines: list[str] = []
    for width in (92, 84, 76, 68, 60, 52):
        lines = textwrap.wrap(text, width)
        if len(lines) <= 2:
            break
    lines = lines[:2]
    height = 96 if len(lines) > 1 else 78
    tail = 16
    image = Image.new("RGBA", (1170, height + tail), (0, 0, 0, 0))
    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.rounded_rectangle(
        (0, tail, 1168, tail + height - 2), radius=20, fill=(0, 0, 0, 95)
    )
    image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(9)))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (0, tail, 1168, tail + height - 2), radius=20, fill=(20, 17, 12, 255)
    )
    draw.polygon(
        [(585 - 24, tail + 2), (585 + 24, tail + 2), (585, 0)],
        fill=(20, 17, 12, 255),
    )
    draw.text((26, tail + 12), tag, font=tag_font, fill=(224, 112, 79, 255))
    y = tail + 32
    for line in lines:
        draw.text((26, y), line, font=text_font, fill=(247, 243, 234, 255))
        y += 22
    path = WORK / f"balao-{index:02d}.png"
    image.save(path)
    return path, 762 - (height + tail)


def decorate(raw: Path, captions: list[dict], marks: list[dict], output: Path) -> Path:
    bubbles = []
    for index, caption in enumerate(captions):
        tag = chapter_tag(caption, marks)
        path, top = make_bubble(caption["text"], tag, index)
        end = caption["end"] or caption["start"] + 2.5
        bubbles.append((path, top, caption["start"], end))
    args: list[str] = ["-i", str(raw)]
    for path, _, _, _ in bubbles:
        args += ["-i", str(path)]
    chain = (
        "[0:v]scale=1170:650[app];"
        "color=c=0xf7f3ea:s=1360x768:r=60[bg];"
        "[bg]drawgrid=w=34:h=34:t=1:c=0x16140f@0.035[grid];"
        "[grid][app]overlay=95:14[base];"
    )
    last = "base"
    for index, (_, top, start, end) in enumerate(bubbles, start=1):
        out = f"b{index}"
        chain += (
            f"[{last}][{index}:v]overlay=95:{top}:"
            f"enable='between(t,{start:.2f},{end:.2f})'[{out}];"
        )
        last = out
    chain += f"[{last}]format=yuv420p[v]"
    duration = raw_duration(raw)
    ffmpeg(
        [
            *args,
            "-filter_complex",
            chain,
            "-map",
            "[v]",
            "-t",
            f"{duration:.3f}",
            "-r",
            str(FPS),
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(output),
        ],
        cwd=WORK,
    )
    return output


def caption_filters(captions: list[dict], offset: float) -> str:
    parts: list[str] = []
    for index, caption in enumerate(captions):
        start = max(0.05, caption["start"] + offset)
        end = max(start + 0.9, (caption["end"] or caption["start"] + 2.5) + offset)
        wrapped = textwrap.fill(caption["text"], 27)
        name = text_file(f"legenda-{index}.txt", wrapped)
        lines = wrapped.count("\n") + 1
        height = 16 * lines + 18
        top = 672 - height
        window = f"between(t,{start:.2f},{end:.2f})"
        parts.append(
            f"drawbox=x=12:y={top}:w=208:h={height}:color=0x0a1018@0.92:t=fill:enable='{window}'"
        )
        parts.append(
            f"drawbox=x=12:y={top}:w=3:h={height}:color=0xc4442a:t=fill:enable='{window}'"
        )
        parts.append(
            f"drawtext=fontfile=segoeui.ttf:textfile={name}:fontcolor=0xf4efe4:"
            f"fontsize=13:line_spacing=4:x=24:y={top + 9}:enable='{window}'"
        )
    return ",".join(parts)


def build(
    intro: Path,
    raw: Path,
    start: float,
    end: float,
    captions: list[dict],
    intro_len: float,
    output: Path,
) -> Path:
    offset = intro_len - start
    filters = caption_filters(captions, offset)
    chain = (
        f"[1:v]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS[scene];"
        f"[0:v][scene]concat=n=2:v=1:a=0[base];"
    )
    chain += f"[base]{filters}[v]" if filters else "[base]null[v]"
    ffmpeg(
        [
            "-i",
            str(intro),
            "-i",
            str(raw),
            "-filter_complex",
            chain,
            "-map",
            "[v]",
            "-r",
            str(FPS),
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "19",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(output),
        ],
        cwd=WORK,
    )
    return output


def poster(final: Path, at: float, image: Path) -> Path:
    ffmpeg(
        [
            "-ss",
            f"{at:.2f}",
            "-i",
            str(final),
            "-frames:v",
            "1",
            "-update",
            "1",
            "-q:v",
            "2",
            str(image),
        ]
    )
    return image


def write_manifest(entries: list[dict], master: dict) -> None:
    manifest = {
        "generated_at": int(time.time() * 1000),
        "folder": str(OUTPUT),
        "master": master,
        "videos": entries,
    }
    (OUTPUT / "videos.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# Roteiro dos vídeos · anota.aqui",
        "",
        f"Uma tomada contínua do console em modo demonstração, {WIDTH}x{HEIGHT}, 60 fps, sem áudio.",
        "A jornada completa e os seis episódios saem da mesma gravação e têm legendas explicativas.",
        "",
        f"## {master['title']}",
        "",
        f"**Arquivo:** `{master['file']}` · **Duração:** {master['duration']}s",
        "",
        master["description"],
        "",
    ]
    for entry in entries:
        lines.extend(
            [
                f"## {entry['title']}",
                "",
                f"**Arquivo:** `{entry['file']}` · **Duração:** {entry['duration']}s",
                "",
                entry["description"],
                "",
                "**Cenas:**",
            ]
        )
        lines.extend(f"- {item}" for item in entry["scenes"])
        lines.extend(["", f"**Abertura:** “{entry['subtitle']}”", ""])
    (OUTPUT / "roteiro.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--intros-only", action="store_true")
    parser.add_argument("--from-raw", action="store_true", help="remonta com o bruto existente")
    parser.add_argument("--record-only", action="store_true", help="só grava a tomada")
    parser.add_argument(
        "--manifest-only",
        action="store_true",
        help="atualiza textos do manifesto e do roteiro sem remontar os vídeos",
    )
    args = parser.parse_args()

    if args.manifest_only:
        path = OUTPUT / "videos.json"
        if not path.is_file():
            raise SystemExit("videos.json ausente")
        manifest = json.loads(path.read_text(encoding="utf-8"))
        for entry in manifest.get("videos", []):
            chapter = next(
                (item for item in CHAPTERS if item["slug"] == entry.get("id")), None
            )
            if chapter:
                entry["description"] = chapter["description"]
                entry["scenes"] = chapter["scenes"]
                entry["subtitle"] = chapter["subtitle"]
        master = manifest.setdefault("master", {})
        master["description"] = (
            "Da primeira mensagem da cliente à entrega: atendimento, pedido, "
            "Pix no modal, cozinha, mapa, pós-venda e os temas da caixa de saída "
            "em uma tomada contínua."
        )
        master["scenes"] = [item["title"] for item in CHAPTERS] + [
            "Temas da caixa de saída"
        ]
        write_manifest(manifest.get("videos", []), master)
        log(f"roteiro atualizado em {OUTPUT}")
        return 0

    prepare()
    master_intro = make_intro(MASTER, MASTER["counter"], duration=4.0)
    intros = {
        chapter["slug"]: make_intro(chapter, f"{index:02d} / 06")
        for index, chapter in enumerate(CHAPTERS, start=1)
    }
    log(f"introduções prontas em {INTRO_DIR}")
    if args.intros_only:
        return 0

    raw = RAW_DIR / "jornada-completa-bruto.mp4"
    marks: list[dict]
    captions: list[dict]
    if args.from_raw and raw.is_file():
        meta_path = WORK / "tomada.json"
        if not meta_path.is_file():
            raise SystemExit("tomada.json ausente; rode a gravação novamente")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        marks = meta["chapters"]
        captions = meta["captions"]
        end = float(meta["end"])
    else:
        ensure_firefox()
        driver = Bidi()
        try:
            fresh_load(driver)
            raw, take = record(driver)
        finally:
            driver.close()
        marks = take.chapters
        captions = take.captions
        end = take.finish()
        (WORK / "tomada.json").write_text(
            json.dumps(
                {"chapters": marks, "captions": captions, "end": end},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    if args.record_only:
        return 0

    total = raw_duration(raw)
    end = min(end + 0.9, total - 0.1)
    log(f"bruto {total:.1f}s; usando até {end:.1f}s")
    if len(marks) != len(CHAPTERS):
        raise SystemExit(f"esperava {len(CHAPTERS)} capítulos, achei {len(marks)}")

    decorated = WORK / "jornada-decorada.mp4"
    log("compondo a moldura e os balões...")
    decorate(raw, captions, marks, decorated)

    master = build(
        master_intro,
        decorated,
        0.0,
        end,
        [],
        4.0,
        OUTPUT / "jornada-completa.mp4",
    )
    master_image = poster(master, 11.0, OUTPUT / "jornada-completa.jpg")
    info = probe(master)
    stream = (info.get("streams") or [{}])[0]
    master_entry = {
        "id": MASTER["slug"],
        "title": MASTER["title"],
        "subtitle": MASTER["subtitle"],
        "description": "Da primeira mensagem da cliente à entrega: atendimento, pedido, Pix no modal, cozinha, mapa, pós-venda e os temas da caixa de saída em uma tomada contínua.",
        "scenes": [item["title"] for item in CHAPTERS],
        "file": master.name,
        "poster": master_image.name,
        "duration": round(float(info.get("format", {}).get("duration") or 0), 1),
        "width": stream.get("width"),
        "height": stream.get("height"),
        "fps": stream.get("r_frame_rate"),
        "raw": f"brutos/{raw.name}",
        "intro": f"intros/{master_intro.name}",
    }
    log(f"pronto {master.name} ({master_entry['duration']}s)")

    entries = []
    for index, chapter in enumerate(CHAPTERS):
        start = max(0.0, marks[index]["at"] - 0.55)
        stop = end if index == len(CHAPTERS) - 1 else max(start + 3.0, marks[index + 1]["at"] - 0.55)
        final = build(
            intros[chapter["slug"]],
            decorated,
            start,
            stop,
            [],
            3.0,
            OUTPUT / f"{chapter['slug']}.mp4",
        )
        image = poster(final, chapter["poster_at"] + 3.0, OUTPUT / f"{chapter['slug']}.jpg")
        info = probe(final)
        stream = (info.get("streams") or [{}])[0]
        duration = round(float(info.get("format", {}).get("duration") or 0), 1)
        entries.append(
            {
                "id": chapter["slug"],
                "title": chapter["title"],
                "subtitle": chapter["subtitle"],
                "description": chapter["description"],
                "scenes": chapter["scenes"],
                "file": final.name,
                "poster": image.name,
                "duration": duration,
                "width": stream.get("width"),
                "height": stream.get("height"),
                "fps": stream.get("r_frame_rate"),
                "raw": f"brutos/{raw.name}",
                "intro": f"intros/{intros[chapter['slug']].name}",
                "start": round(start - 3.0, 2),
                "end": round(stop - 3.0, 2),
            }
        )
        log(f"pronto {final.name} ({duration}s)")
    write_manifest(entries, master_entry)
    log(f"vídeos finais em {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
