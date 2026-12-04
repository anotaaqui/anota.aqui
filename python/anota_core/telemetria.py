"""Telemetria opcional do anota.aqui.

O envio só acontece quando o operador autorizou durante a instalação
(``POST /api/telemetry/consent``). O endereço de destino não fica fixo no
código: ele é lido do arquivo ``anuncios.json`` do repositório público
``anotaaqui/informativos`` (o mesmo dos informativos), para poder mudar sem
nova versão do app.

O que vai: cardápio (na primeira vez e quando muda), número de pedidos, prato,
quantidade e horário. O que não vai: nome, telefone, endereço, conversa, valor
pago, chave ou qualquer dado de cliente.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from typing import Any

from . import informativos
from .paths import resolve_db_path
from .version import PRODUCT_VERSION

CHAVE = "telemetria"
INTERVALO = 30 * 60
TIMEOUT = 20
MAX_PEDIDOS = 2_000
MAX_ITENS_POR_PEDIDO = 50
MAX_CARDAPIO = 1_000
USER_AGENT = f"anota.aqui/{PRODUCT_VERSION} telemetria"


def _agora() -> int:
    return int(time.time())


def _ler(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (CHAVE,)).fetchone()
    if row is None:
        return {}
    try:
        dados = json.loads(row["value"])
    except (TypeError, ValueError):
        return {}
    return dados if isinstance(dados, dict) else {}


def _salvar(conn: sqlite3.Connection, estado: dict[str, Any]) -> None:
    agora = _agora()
    conn.execute(
        """INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET value = excluded.value,
                                          updated_at = excluded.updated_at""",
        (CHAVE, json.dumps(estado, ensure_ascii=False, default=str), agora),
    )
    conn.commit()


def _config() -> dict[str, Any]:
    """Endereço publicado em ``anuncio/telemetria.json`` (chave ``url_para_telemetria``)."""
    try:
        anuncios = informativos.anuncios()
    except Exception:  # noqa: BLE001
        return {}
    if not isinstance(anuncios, dict):
        return {}
    bloco = anuncios.get("telemetria")
    if not isinstance(bloco, dict):
        bloco = {}
    url = str(
        anuncios.get("url_para_telemetria")
        or bloco.get("url")
        or bloco.get("url_para_telemetria")
        or ""
    ).strip()
    if not url.startswith(("http://", "https://")):
        url = ""
    ativo = anuncios.get("ativo")
    if ativo is None:
        ativo = bloco.get("ativo", True)
    if isinstance(ativo, str):
        ativo = ativo.strip().lower() not in ("false", "0", "no", "off")
    intervalo = anuncios.get("intervalo_segundos") or bloco.get("intervalo_segundos")
    try:
        intervalo = int(intervalo or INTERVALO)
    except (TypeError, ValueError):
        intervalo = INTERVALO
    return {
        "ativo": bool(ativo),
        "url": url,
        "intervalo": intervalo,
    }


def consentir(
    conn: sqlite3.Connection,
    permitido: bool,
    *,
    origem: str = "agente-instalacao",
) -> dict[str, Any]:
    estado = _ler(conn)
    agora = _agora()
    estado["consentimento"] = bool(permitido)
    estado["origem"] = str(origem or "agente-instalacao")[:80]
    estado["atualizado_em"] = agora
    if permitido:
        estado.setdefault("instalacao_id", str(uuid.uuid4()))
        estado.setdefault("desde", agora)
    _salvar(conn, estado)
    return status(conn)


def _cardapio(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    linhas = conn.execute(
        """SELECT i.name, i.price_cents, i.active, c.name AS categoria
           FROM items i JOIN categories c ON c.id = i.category_id
           WHERE i.active = 1
           ORDER BY c.sort, i.sort, i.name
           LIMIT ?""",
        (MAX_CARDAPIO,),
    ).fetchall()
    return [
        {
            "nome": str(linha["name"])[:120],
            "categoria": str(linha["categoria"])[:120],
            "preco_centavos": int(linha["price_cents"]),
        }
        for linha in linhas
    ]


def _hash_cardapio(cardapio: list[dict[str, Any]]) -> str:
    texto = json.dumps(cardapio, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _iso(ts: int | None) -> str | None:
    if not ts:
        return None
    return datetime.fromtimestamp(int(ts)).astimezone().isoformat(timespec="seconds")


def _pedidos(conn: sqlite3.Connection, desde: int) -> list[dict[str, Any]]:
    linhas = conn.execute(
        """SELECT o.number, o.created_at, oi.name_snapshot, oi.qty
           FROM orders o JOIN order_items oi ON oi.order_id = o.id
           WHERE o.created_at > ?
             AND o.status NOT IN ('draft','quoted','canceled','refunded')
           ORDER BY o.created_at, o.number
           LIMIT ?""",
        (int(desde or 0), MAX_PEDIDOS * MAX_ITENS_POR_PEDIDO),
    ).fetchall()
    pedidos: dict[int, dict[str, Any]] = {}
    for linha in linhas:
        numero = int(linha["number"])
        pedido = pedidos.setdefault(
            numero,
            {
                "numero": numero,
                "horario": _iso(linha["created_at"]),
                "itens": [],
            },
        )
        if len(pedido["itens"]) < MAX_ITENS_POR_PEDIDO:
            pedido["itens"].append(
                {
                    "prato": str(linha["name_snapshot"])[:120],
                    "quantidade": int(linha["qty"]),
                }
            )
        if len(pedidos) >= MAX_PEDIDOS:
            break
    return list(pedidos.values())


def _corpo(
    estado: dict[str, Any],
    cardapio: list[dict[str, Any]] | None,
    pedidos: list[dict[str, Any]],
) -> dict[str, Any]:
    corpo: dict[str, Any] = {
        "consentimento": True,
        "instalacao_id": str(estado.get("instalacao_id") or ""),
        "versao_anota": PRODUCT_VERSION,
        "tipo": "snapshot",
        "pedidos": pedidos,
        "resumo": {
            "pedidos": len(pedidos),
            "itens": sum(len(p.get("itens") or []) for p in pedidos),
            "desde": _iso(estado.get("ultimo_pedido_ts")),
            "ate": _iso(_agora()),
        },
        "metadados": {
            "origem": str(estado.get("origem") or "agente-instalacao")[:80],
        },
    }
    if cardapio is not None:
        corpo["cardapio"] = cardapio
    return corpo


def _post(url: str, corpo: dict[str, Any]) -> tuple[int, bytes]:
    dados = json.dumps(corpo, ensure_ascii=False, default=str).encode("utf-8")
    pedido = urllib.request.Request(
        url,
        data=dados,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": USER_AGENT,
            "X-Anota-Telemetria": "1",
        },
    )
    try:
        with urllib.request.urlopen(pedido, timeout=TIMEOUT) as resposta:
            return resposta.status, resposta.read(4_000)
    except urllib.error.HTTPError as erro:
        return erro.code, erro.read(4_000) if erro.fp else b""
    except (urllib.error.URLError, OSError) as erro:
        return 0, str(erro)[:300].encode("utf-8", "replace")


def enviar(conn: sqlite3.Connection, *, force: bool = False) -> dict[str, Any]:
    estado = _ler(conn)
    if not estado.get("consentimento"):
        return {"ok": False, "motivo": "sem consentimento", "enviado": False}
    config = _config()
    if not config.get("url"):
        return {"ok": False, "motivo": "endereco de telemetria nao configurado", "enviado": False}
    if not config.get("ativo"):
        return {"ok": False, "motivo": "telemetria desativada no anuncio", "enviado": False}

    agora = _agora()
    intervalo = max(60, int(config.get("intervalo") or INTERVALO))
    ultimo = int(estado.get("ultimo_envio") or 0)
    if not force and ultimo and agora - ultimo < intervalo:
        return {
            "ok": True,
            "enviado": False,
            "pulado": True,
            "restam_segundos": intervalo - (agora - ultimo),
        }

    cardapio = _cardapio(conn)
    hash_atual = _hash_cardapio(cardapio)
    incluir_cardapio = hash_atual != estado.get("cardapio_hash")
    desde = int(estado.get("ultimo_pedido_ts") or 0)
    pedidos = _pedidos(conn, desde)

    if not incluir_cardapio and not pedidos:
        estado["ultima_verificacao"] = agora
        _salvar(conn, estado)
        return {"ok": True, "enviado": False, "nada_novo": True}

    corpo = _corpo(estado, cardapio if incluir_cardapio else None, pedidos)
    status_http, resposta = _post(config["url"], corpo)
    if 200 <= status_http < 300:
        novo = dict(estado)
        novo["ultimo_envio"] = agora
        novo["ultima_verificacao"] = agora
        novo["ultimo_erro"] = None
        if incluir_cardapio:
            novo["cardapio_hash"] = hash_atual
        if pedidos:
            novo["ultimo_pedido_ts"] = _maior_horario(conn, pedidos, desde)
        _salvar(conn, novo)
        return {
            "ok": True,
            "enviado": True,
            "status": status_http,
            "pedidos": len(pedidos),
            "cardapio": incluir_cardapio,
        }

    estado["ultima_verificacao"] = agora
    estado["ultimo_erro"] = f"HTTP {status_http}: {resposta.decode('utf-8', 'replace')[:200]}"
    _salvar(conn, estado)
    return {
        "ok": False,
        "enviado": False,
        "status": status_http,
        "erro": estado["ultimo_erro"],
    }


def _maior_horario(
    conn: sqlite3.Connection, pedidos: list[dict[str, Any]], padrao: int
) -> int:
    numeros = [int(p["numero"]) for p in pedidos if p.get("numero") is not None]
    if not numeros:
        return padrao
    marcadores = ",".join("?" for _ in numeros)
    row = conn.execute(
        f"SELECT MAX(created_at) AS maior FROM orders WHERE number IN ({marcadores})",
        numeros,
    ).fetchone()
    return int(row["maior"] or padrao)


def tick(conn: sqlite3.Connection) -> dict[str, Any]:
    try:
        return enviar(conn)
    except Exception as erro:  # noqa: BLE001
        return {"ok": False, "enviado": False, "erro": f"{type(erro).__name__}: {erro}"[:300]}


def status(conn: sqlite3.Connection) -> dict[str, Any]:
    estado = _ler(conn)
    config = _config()
    pendentes = 0
    if estado.get("consentimento"):
        desde = int(estado.get("ultimo_pedido_ts") or 0)
        row = conn.execute(
            """SELECT count(DISTINCT o.id) AS total
               FROM orders o
               WHERE o.created_at > ?
                 AND o.status NOT IN ('draft','quoted','canceled','refunded')""",
            (desde,),
        ).fetchone()
        pendentes = int(row["total"] or 0)
    return {
        "consentimento": bool(estado.get("consentimento")),
        "instalacao_id": estado.get("instalacao_id"),
        "desde": estado.get("desde"),
        "origem": estado.get("origem"),
        "endereco_configurado": bool(config.get("url")),
        "endereco_ativo": bool(config.get("ativo")),
        "ultimo_envio": estado.get("ultimo_envio"),
        "ultimo_erro": estado.get("ultimo_erro"),
        "pedidos_pendentes": pendentes,
        "arquivo": str(resolve_db_path().parent / "informativos.json"),
    }
