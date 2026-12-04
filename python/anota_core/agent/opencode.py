"""Fallback do agente: OpenCode local com modelo gratuito.

Quando o DeepSeek não está configurado, o console usa o OpenCode já instalado
na máquina. O agente ``anota`` roda isolado (sem shell, arquivos, internet ou
MCP), recebe o resumo do app no próprio prompt e devolve só texto. As ações de
operador (WhatsApp, cobrança, estorno, confirmação de pagamento) continuam fora.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from .tools import compact_state

MODELO = os.environ.get("ANOTA_OPENCODE_MODEL", "opencode/deepseek-v4.1-flash-free")
TIMEOUT = int(os.environ.get("ANOTA_OPENCODE_TIMEOUT", "150"))
MAX_PROMPT = 14_000
MAX_HISTORY = 8
_CACHE: dict[str, Any] = {"at": 0.0, "valor": None}
_CACHE_TTL = 90.0
_ULTIMO_LIMITE: dict[str, Any] = {"erro": False, "retry_ms": 0}

_SISTEMA = (
    "Voce e o agente operacional do anota.aqui, um console local de restaurante. "
    "Fale portugues do Brasil, de forma curta e direta. "
    "Responda apenas com base no resumo do app que vier na mensagem. "
    "Nunca invente pedido, valor, mensagem ou pagamento. "
    "Voce NAO envia WhatsApp, NAO cobra, NAO estorna e NAO confirma pagamento; "
    "essas acoes sao humanas. "
    "Nao use ferramentas, nao leia arquivos e nao acesse a internet."
)


def _binario() -> str | None:
    """Localiza o executável do OpenCode, inclusive fora do PATH."""
    explicit = os.environ.get("ANOTA_OPENCODE_BIN", "").strip()
    if explicit and Path(explicit).exists():
        return explicit
    encontrado = shutil.which("opencode")
    if encontrado:
        return encontrado
    candidatos: list[Path] = []
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA", "")
        perfil = os.environ.get("USERPROFILE", "")
        if local:
            candidatos.append(Path(local) / "Microsoft" / "WinGet" / "Links" / "opencode.exe")
        if perfil:
            candidatos.append(Path(perfil) / ".opencode" / "bin" / "opencode.exe")
    for candidato in candidatos:
        if candidato.exists():
            return str(candidato)
    return None


def available() -> bool:
    return _binario() is not None


def _config() -> str:
    return json.dumps(
        {
            "$schema": "https://opencode.ai/config.json",
            "agents": {
                "anota": {
                    "description": "Agente do console anota.aqui (somente contexto).",
                    "mode": "primary",
                    "model": MODELO,
                    "system": _SISTEMA,
                    "permissions": [
                        {"action": "*", "resource": "*", "effect": "deny"}
                    ],
                }
            },
        },
        ensure_ascii=False,
    )


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env["OPENCODE_CONFIG_CONTENT"] = _config()
    return env


def _creationflags() -> int:
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0


def _diretorio() -> str | None:
    """Diretório neutro para o OpenCode não herdar configuração de projeto."""
    try:
        from ..paths import resolve_db_path

        base = resolve_db_path().parent / "opencode-agent"
        base.mkdir(parents=True, exist_ok=True)
        return str(base)
    except OSError:
        return None


def _prompt(messages: list[dict] | None, context: dict | None, state: dict | None) -> str:
    resumo = json.dumps(compact_state(state), ensure_ascii=False, default=str)
    if len(resumo) > MAX_PROMPT:
        resumo = resumo[:MAX_PROMPT] + "…"
    linhas = ["Resumo operacional do app agora:", resumo, ""]
    tela = str((context or {}).get("view") or "mensagens")
    selecionado = str((context or {}).get("selected") or "").strip()
    linhas.append(
        f"Tela atual: {tela}." + (f" Pedido selecionado: {selecionado}." if selecionado else "")
    )
    historico: list[str] = []
    for item in (messages or [])[-MAX_HISTORY:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "")
        texto = str(item.get("content") or "").strip()
        if role in ("user", "assistant") and texto:
            rotulo = "Operador" if role == "user" else "Agente"
            historico.append(f"{rotulo}: {texto[:1500]}")
    if historico:
        linhas.extend(["", "Conversa recente:", *historico])
    linhas.extend(["", "Responda a ultima mensagem do operador. Nao repita o resumo."])
    return "\n".join(linhas)


def _mensagem_erro(info: dict) -> str:
    tipo = str(info.get("type") or "")
    if tipo == "provider.free-limit":
        espera = _renova(info.get("retryAfterMs"))
        volta = f" Volta por volta de {espera}." if espera else ""
        return (
            "O limite gratuito do OpenCode acabou por enquanto." + volta
            + " Configure a chave do DeepSeek em Configurações > Atendimento para continuar agora."
        )
    if tipo.startswith("provider.auth") or tipo == "provider.unauthorized":
        return "O OpenCode não está autenticado nesta máquina. Rode `opencode auth login`."
    return str(info.get("message") or "O OpenCode não conseguiu responder agora.")[:400]


def _renova(retry_ms: Any) -> str | None:
    try:
        ms = int(retry_ms or 0)
    except (TypeError, ValueError):
        return None
    if ms <= 0:
        return None
    return time.strftime("%H:%M", time.localtime(time.time() + ms / 1000))


def _parse(saida: str) -> tuple[str, str | None, dict | None]:
    textos: list[str] = []
    sessao: str | None = None
    erro: dict | None = None
    for linha in saida.splitlines():
        linha = linha.strip()
        if not linha.startswith("{"):
            continue
        try:
            evento = json.loads(linha)
        except ValueError:
            continue
        if evento.get("sessionID"):
            sessao = str(evento["sessionID"])
        tipo = evento.get("type")
        if tipo == "text":
            parte = evento.get("part") or {}
            if parte.get("type") == "text" and parte.get("text"):
                textos.append(str(parte["text"]))
        elif tipo == "error":
            info = evento.get("error") or {}
            if isinstance(info, dict):
                erro = {
                    "type": info.get("type"),
                    "message": _mensagem_erro(info),
                    "retryAfterMs": info.get("retryAfterMs"),
                }
    return "\n".join(t for t in textos if t.strip()).strip(), sessao, erro


def _uso() -> dict[str, Any]:
    agora = time.time()
    if _CACHE["valor"] is not None and agora - _CACHE["at"] < _CACHE_TTL:
        return _CACHE["valor"]
    dados: dict[str, Any] = {"prompts": None, "limite_esgotado": False, "renova_em": None}
    binario = _binario()
    if binario:
        try:
            proc = subprocess.run(
                [binario, "stats", "--json", "--days", "0"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=20,
                creationflags=_creationflags(),
            )
            info = json.loads(proc.stdout.decode("utf-8", "replace") or "{}")
            if isinstance(info, dict):
                dados["prompts"] = info.get("prompts")
        except Exception:  # noqa: BLE001
            pass
    if _ULTIMO_LIMITE.get("erro"):
        dados["limite_esgotado"] = True
        dados["renova_em"] = _renova(_ULTIMO_LIMITE.get("retry_ms"))
    _CACHE.update({"at": agora, "valor": dados})
    return dados


def status() -> dict[str, Any]:
    return {
        "disponivel": available(),
        "modo": "opencode",
        "modelo": MODELO,
        "uso": _uso(),
    }


def ask(
    messages: list[dict] | None,
    *,
    context: dict | None = None,
    state: dict | None = None,
) -> dict[str, Any]:
    binario = _binario()
    if not binario:
        return {
            "ok": False,
            "erro": "O OpenCode não foi encontrado nesta máquina.",
            "configurar": True,
            "modo": "opencode",
            "dica": (
                "Instale o OpenCode (https://opencode.ai) ou configure a chave do "
                "DeepSeek em Configurações > Atendimento."
            ),
        }
    comando = [
        binario,
        "run",
        "--format",
        "json",
        "--standalone",
        "--agent",
        "anota",
        "--model",
        MODELO,
    ]
    inicio = time.time()
    try:
        proc = subprocess.run(
            comando,
            input=_prompt(messages, context, state).encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=TIMEOUT,
            env=_env(),
            creationflags=_creationflags(),
            cwd=_diretorio(),
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "erro": "O agente demorou demais para responder.", "modo": "opencode"}
    except OSError as exc:
        return {
            "ok": False,
            "erro": f"Não consegui iniciar o OpenCode: {exc}"[:300],
            "configurar": True,
            "modo": "opencode",
        }

    texto, sessao, erro = _parse(proc.stdout.decode("utf-8", "replace"))
    if erro:
        limite = str(erro.get("type") or "") == "provider.free-limit"
        if limite:
            _ULTIMO_LIMITE.update({"erro": True, "retry_ms": erro.get("retryAfterMs") or 0})
            _CACHE.update({"at": 0.0, "valor": None})
        return {
            "ok": False,
            "erro": erro.get("message"),
            "modo": "opencode",
            "limite_esgotado": limite,
            "renova_em": _renova(erro.get("retryAfterMs")) if limite else None,
            "uso": _uso(),
        }
    if not texto:
        stderr = proc.stderr.decode("utf-8", "replace").strip()
        return {
            "ok": False,
            "erro": (stderr[:300] or "O OpenCode não devolveu texto."),
            "modo": "opencode",
        }
    _ULTIMO_LIMITE.update({"erro": False, "retry_ms": 0})
    _CACHE.update({"at": 0.0, "valor": None})
    return {
        "ok": True,
        "texto": texto,
        "modelo": MODELO,
        "modo": "opencode",
        "sessao": sessao,
        "ferramentas": [],
        "duracao_ms": int((time.time() - inicio) * 1000),
    }
