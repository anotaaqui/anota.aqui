"""Informativos da comunidade anota.aqui.

A cada 30 minutos o console consulta o repositório público
``anotaaqui/informativos`` e transforma cada arquivo ``.md`` novo em uma
notificação local (kind ``system``). Nada é enviado a ninguém: o aviso aparece
na central de notificações do operador.

Formato do arquivo (frontmatter opcional):

    ---
    title: Título curto
    date: 2026-12-04
    expires: 2027-01-31
    severity: info | warn | bad
    ---
    Corpo em markdown, curto.

Arquivos ``README.md`` e nomes começando com ``_`` são ignorados.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from . import alerts
from .paths import resolve_db_path
from .version import PRODUCT_VERSION

REPO = os.environ.get("ANOTA_INFORMATIVOS_REPO", "anotaaqui/informativos")
BRANCH = os.environ.get("ANOTA_INFORMATIVOS_BRANCH", "main")
INTERVALO = 30 * 60
MAX_NOVOS = 20
TIMEOUT = 15
PREFIXO = "informativo:"
ANUNCIO_CONFIG = os.environ.get(
    "ANOTA_ANUNCIO_CONFIG", "anuncio/telemetria.json"
)


def _api() -> str:
    return f"https://api.github.com/repos/{REPO}/contents/?ref={BRANCH}"


def _raw(nome: str) -> str:
    return f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{urllib.parse.quote(nome)}"


def _estado_path() -> Path:
    return resolve_db_path().parent / "informativos.json"


def _ler_estado() -> dict[str, Any]:
    try:
        dados = json.loads(_estado_path().read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _salvar_estado(estado: dict[str, Any]) -> None:
    caminho = _estado_path()
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        ignorados = list(estado.get("ignorados") or [])[-500:]
        estado = {**estado, "ignorados": ignorados}
        caminho.write_text(json.dumps(estado, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def anuncios() -> dict[str, Any]:
    """Configuração publicada na pasta ``anuncio`` do repositório oficial.

    ``anuncio/telemetria.json`` traz ``url_para_telemetria``, que pode mudar
    sem nova versão do console.
    """
    dados = _ler_estado().get("anuncios")
    return dados if isinstance(dados, dict) else {}


def _get(url: str) -> tuple[int, bytes]:
    pedido = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"anota.aqui/{PRODUCT_VERSION}",
            "Accept": "application/vnd.github+json, text/plain, */*",
        },
    )
    try:
        with urllib.request.urlopen(pedido, timeout=TIMEOUT) as resposta:
            return resposta.status, resposta.read(256_000)
    except urllib.error.HTTPError as erro:
        return erro.code, b""


def _parse(texto: str) -> tuple[dict[str, str], str]:
    linhas = texto.splitlines()
    if not linhas or linhas[0].strip() != "---":
        return {}, texto
    meta: dict[str, str] = {}
    for indice, linha in enumerate(linhas[1:], start=1):
        if linha.strip() == "---":
            return meta, "\n".join(linhas[indice + 1 :])
        if ":" in linha:
            chave, _, valor = linha.partition(":")
            meta[chave.strip().lower()] = valor.strip().strip('"').strip("'")
    return {}, texto


def _data(valor: str | None) -> int | None:
    if not valor:
        return None
    try:
        return int(time.mktime(time.strptime(valor[:10], "%Y-%m-%d")))
    except ValueError:
        return None


def _ativo(meta: dict[str, str], agora: int) -> bool:
    inicio = _data(meta.get("date") or meta.get("published"))
    if inicio is not None and inicio > agora + 86_400:
        return False
    fim = _data(meta.get("expires"))
    if fim is not None and fim < agora:
        return False
    return True


def _limpar(corpo: str) -> str:
    linhas = []
    for linha in corpo.strip().splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("<!--"):
            continue
        while linha.startswith("#"):
            linha = linha[1:].strip()
        linha = linha.replace("**", "").replace("__", "").replace("`", "")
        if linha.startswith("- "):
            linha = "• " + linha[2:]
        linhas.append(linha)
    return "\n".join(linhas)[:2_000]


def _nome_arquivo(item: dict[str, Any]) -> str:
    return str(item.get("name") or "")


def _e_informativo(item: dict[str, Any]) -> bool:
    nome = _nome_arquivo(item).lower()
    return (
        item.get("type") == "file"
        and nome.endswith(".md")
        and not nome.startswith("_")
        and not nome.startswith(".")
        and nome != "readme.md"
    )


def sync(conn, *, force: bool = False) -> dict[str, Any]:
    agora = int(time.time())
    estado = _ler_estado()
    ultima = int(estado.get("ultima_verificacao") or 0)
    if not force and agora - ultima < INTERVALO:
        return {"ok": True, "pulado": True, "restam_segundos": INTERVALO - (agora - ultima)}

    status, corpo = _get(_api())
    if status == 404:
        _salvar_estado({**estado, "ultima_verificacao": agora, "erro": "repositório ainda não publicado"})
        return {"ok": True, "novos": 0, "motivo": "repositório ainda não publicado"}
    if status == 403:
        _salvar_estado({**estado, "ultima_verificacao": agora, "erro": "limite do GitHub"})
        return {"ok": False, "novos": 0, "erro": "limite de consultas do GitHub; tenta de novo mais tarde"}
    if status != 200:
        _salvar_estado({**estado, "ultima_verificacao": agora, "erro": f"HTTP {status}"})
        return {"ok": False, "novos": 0, "erro": f"HTTP {status}"}

    try:
        arquivos = json.loads(corpo.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return {"ok": False, "novos": 0, "erro": "resposta inválida do GitHub"}
    if not isinstance(arquivos, list):
        return {"ok": False, "novos": 0, "erro": "resposta inesperada do GitHub"}

    anuncios = estado.get("anuncios")
    try:
        status_config, corpo_config = _get(_raw(ANUNCIO_CONFIG))
    except Exception:  # noqa: BLE001
        status_config, corpo_config = 0, b""
    if status_config == 200:
        try:
            lido = json.loads(corpo_config.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            lido = None
        if isinstance(lido, dict):
            anuncios = lido

    vistos = {
        linha["ref"]
        for linha in conn.execute(
            "SELECT ref FROM notifications WHERE kind = 'system' AND ref LIKE ?",
            (PREFIXO + "%",),
        ).fetchall()
    }
    ignorados = set(estado.get("ignorados") or [])
    novos = 0
    for item in sorted(arquivos, key=_nome_arquivo):
        if not _e_informativo(item):
            continue
        ref = PREFIXO + str(item.get("sha") or _nome_arquivo(item))
        if ref in vistos or ref in ignorados:
            continue
        if novos >= MAX_NOVOS:
            break
        url = item.get("download_url") or _raw(_nome_arquivo(item))
        status_arquivo, bruto = _get(url)
        if status_arquivo != 200:
            continue
        meta, corpo_md = _parse(bruto.decode("utf-8", "replace"))
        if not _ativo(meta, agora):
            ignorados.add(ref)
            continue
        texto = _limpar(corpo_md)
        if not texto:
            ignorados.add(ref)
            continue
        titulo = (meta.get("title") or _nome_arquivo(item).removesuffix(".md")).strip()
        alerta = alerts.add(
            conn,
            kind="system",
            ref=ref,
            title=titulo[:120],
            body=texto,
            payload={
                "kind": "informativo",
                "url": item.get("html_url") or f"https://github.com/{REPO}/blob/{BRANCH}/{_nome_arquivo(item)}",
                "arquivo": _nome_arquivo(item),
                "data": meta.get("date"),
                "severidade": meta.get("severity") or "info",
            },
        )
        if alerta:
            novos += 1
    conn.commit()
    _salvar_estado(
        {
            **estado,
            "ultima_verificacao": agora,
            "erro": None,
            "ignorados": list(ignorados),
            "anuncios": anuncios if isinstance(anuncios, dict) else {},
            "ultimo_resultado": {"novos": novos, "arquivos": len(arquivos)},
        }
    )
    return {"ok": True, "novos": novos, "arquivos": len(arquivos)}
