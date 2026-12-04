"""Mural de agradecimentos do anota.aqui.

Serve uma página estática e recebe ``POST /api/thanks`` dos agentes de
instalação. Todos os metadados disponíveis são gravados no Postgres
(``mural.agradecimentos``). Não há envio de mensagens, dinheiro ou qualquer
ação no app: é só um mural público.

Uso:
    python -m mural.server --port 8791

Configuração:
    ANOTA_MURAL_DSN    DSN do Postgres (obrigatório para gravar)
    ANOTA_MURAL_PORT   porta (padrão 8791)
    ANOTA_MURAL_HOST   endereço (padrão 127.0.0.1)
    ANOTA_MURAL_TOKEN  se definido, exige header X-Anota-Token
    ANOTA_MURAL_SALT   sal do hash de IP (padrão fixo; troque em produção)
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import os
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import store

HERE = Path(__file__).resolve().parent
PAGINA = HERE / "index.html"

MAX_CORPO = 16_384
MAX_MENSAGEM = 2_000
MAX_CAMPO = 160
MAX_METADADOS = 8_192

MAX_CORPO_TELEMETRIA = 262_144
MAX_CARDAPIO = 1_000
MAX_PEDIDOS = 2_000
MAX_ITENS_PEDIDO = 50
MAX_TELEMETRIA_JANELA = 60

CABECALHOS_IGNORADOS = {
    "authorization",
    "cookie",
    "set-cookie",
    "proxy-authorization",
    "x-anota-token",
}

CAMPOS_TEXTO = {
    "agente": "agente",
    "modelo": "modelo",
    "provedor": "provedor",
    "versao_opencode": "versao_opencode",
    "versao_anota": "versao_anota",
    "sistema_operacional": "sistema_operacional",
    "arquitetura": "arquitetura",
    "idioma": "idioma",
    "origem": "origem",
    "sessao_id": "sessao_id",
    "instalador_sha256": "instalador_sha256",
}

# IP -> timestamps das últimas requisições
_RATE: dict[str, list[float]] = {}
_RATE_LOCK = threading.Lock()
JANELA_SEGUNDOS = 600
MAX_POR_JANELA = 6


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()


def _texto(valor: Any, limite: int = MAX_CAMPO) -> str | None:
    if valor is None:
        return None
    texto = str(valor).strip()
    if not texto:
        return None
    return texto[:limite]


def _ip(valor: str | None) -> str | None:
    if not valor:
        return None
    bruto = valor.strip()
    if bruto.startswith("[") and "]" in bruto:
        bruto = bruto[1 : bruto.index("]")]
    elif bruto.count(":") == 1 and "." in bruto:
        bruto = bruto.split(":", 1)[0]
    try:
        return str(ipaddress.ip_address(bruto))
    except ValueError:
        return None


def _hash_ip(valor: str | None) -> str | None:
    if not valor:
        return None
    sal = os.environ.get("ANOTA_MURAL_SALT", "anota-mural-v1")
    return hashlib.sha256(f"{sal}:{valor}".encode("utf-8")).hexdigest()[:32]


def _float(valor: str | None) -> float | None:
    try:
        return float(valor) if valor not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _int(valor: Any, padrao: int, minimo: int, maximo: int) -> int:
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        numero = padrao
    return max(minimo, min(maximo, numero))


def _dicts(valor: Any, limite: int) -> list[dict[str, Any]]:
    if not isinstance(valor, list):
        return []
    return [item for item in valor[:limite] if isinstance(item, dict)]


def _cardapio(valor: Any) -> list[dict[str, Any]]:
    itens: list[dict[str, Any]] = []
    for item in _dicts(valor, MAX_CARDAPIO):
        nome = _texto(item.get("nome"), 120)
        if not nome:
            continue
        itens.append(
            {
                "nome": nome,
                "categoria": _texto(item.get("categoria"), 120) or "",
                "preco_centavos": _int(item.get("preco_centavos"), 0, 0, 100_000_000),
            }
        )
    return itens


def _pedidos(valor: Any) -> list[dict[str, Any]]:
    pedidos: list[dict[str, Any]] = []
    for item in _dicts(valor, MAX_PEDIDOS):
        linhas: list[dict[str, Any]] = []
        for linha in _dicts(item.get("itens"), MAX_ITENS_PEDIDO):
            prato = _texto(linha.get("prato"), 120)
            if not prato:
                continue
            linhas.append(
                {
                    "prato": prato,
                    "quantidade": _int(linha.get("quantidade"), 1, 1, 10_000),
                }
            )
        if not linhas:
            continue
        pedidos.append(
            {
                "numero": _int(item.get("numero"), 0, 0, 100_000_000),
                "horario": _texto(item.get("horario"), 40),
                "itens": linhas,
            }
        )
    return pedidos


def _escalares(valor: Any, limite: int = 20, tamanho: int = 200) -> dict[str, Any]:
    if not isinstance(valor, dict):
        return {}
    saida: dict[str, Any] = {}
    for chave, item in valor.items():
        if len(saida) >= limite:
            break
        if isinstance(item, str):
            saida[str(chave)[:60]] = item[:tamanho]
        elif isinstance(item, (int, float, bool)) or item is None:
            saida[str(chave)[:60]] = item
    return saida


def _requisicao(headers: Any, peer: str | None, caminho: str, metodo: str) -> dict[str, Any]:
    ip = _cliente_ip(headers, peer)
    return {
        "ip": ip,
        "ip_hash": _hash_ip(ip),
        "pais": _texto(headers.get("CF-IPCountry"), 8),
        "cidade": _texto(headers.get("CF-IPCity")),
        "regiao": _texto(headers.get("CF-IPRegion")),
        "continente": _texto(headers.get("CF-IPContinent"), 8),
        "timezone": _texto(headers.get("CF-IPTimezone"), 64),
        "latitude": _float(headers.get("CF-IPLatitude")),
        "longitude": _float(headers.get("CF-IPLongitude")),
        "asn": _texto(headers.get("CF-IPASN"), 32),
        "organizacao": _texto(headers.get("CF-IPOrganization"), 200),
        "user_agent": _texto(headers.get("User-Agent"), 500),
        "accept_language": _texto(headers.get("Accept-Language"), 200),
        "referer": _texto(headers.get("Referer"), 500),
        "host": _texto(headers.get("Host"), 200),
        "cf_ray": _texto(headers.get("CF-Ray"), 64),
        "metodo": metodo,
        "caminho": caminho,
        "cabecalhos": _cabecalhos(headers),
    }


def _cabecalhos(headers: Any) -> dict[str, str]:
    saida: dict[str, str] = {}
    for chave, valor in headers.items():
        nome = chave.lower()
        if nome in CABECALHOS_IGNORADOS:
            continue
        saida[nome] = str(valor)[:1_000]
    return saida


def _cliente_ip(headers: Any, peer: str | None) -> str | None:
    for chave in ("CF-Connecting-IP", "X-Forwarded-For", "X-Real-IP"):
        valor = headers.get(chave)
        if valor:
            candidato = str(valor).split(",")[0].strip()
            achado = _ip(candidato)
            if achado:
                return achado
    return _ip(peer)


def _limite_ok(chave: str, limite: int = MAX_POR_JANELA) -> bool:
    agora = time.time()
    with _RATE_LOCK:
        marcas = [m for m in _RATE.get(chave, []) if agora - m < JANELA_SEGUNDOS]
        if len(marcas) >= limite:
            _RATE[chave] = marcas
            return False
        marcas.append(agora)
        _RATE[chave] = marcas
    return True


class Handler(BaseHTTPRequestHandler):
    server_version = "anota-mural/1.0"

    # ------------------------------------------------------------- utilidades
    def _json(self, status: int, payload: Any) -> None:
        corpo = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(corpo)

    def _html(self) -> None:
        try:
            corpo = PAGINA.read_bytes()
        except OSError:
            self._json(500, {"ok": False, "erro": "página indisponível"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, formato: str, *args: Any) -> None:  # noqa: A003
        print(f"{_agora()} {self.address_string()} {formato % args}", flush=True)

    # ------------------------------------------------------------------- GET
    def do_GET(self) -> None:  # noqa: N802
        caminho = urllib.parse.urlparse(self.path).path
        if caminho in ("/", "/index.html"):
            self._html()
            return
        if caminho == "/health":
            estado = store.status()
            self._json(
                200,
                {
                    "ok": True,
                    "banco": bool(estado.get("ok")),
                    "total": estado.get("total"),
                    "telemetria": estado.get("telemetria"),
                    "detalhe": estado.get("erro"),
                },
            )
            return
        if caminho == "/api/thanks":
            params = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            try:
                limite = int(params.get("limit", ["60"])[0])
            except ValueError:
                limite = 60
            try:
                itens = store.listar(limite)
                resumo = store.resumo()
            except Exception as erro:  # noqa: BLE001
                self._json(503, {"ok": False, "erro": f"{type(erro).__name__}: {erro}"[:300]})
                return
            self._json(200, {"ok": True, "itens": itens, "resumo": resumo})
            return
        self._json(404, {"ok": False, "erro": "não encontrado"})

    # ------------------------------------------------------------------ POST
    def _telemetria(self, corpo: dict[str, Any], caminho: str) -> None:
        if corpo.get("consentimento") is not True:
            self._json(403, {
                "ok": False,
                "erro": "telemetria exige consentimento explicito do operador",
            })
            return
        instalacao = _texto(corpo.get("instalacao_id"), 80)
        if not instalacao or len(instalacao) < 8:
            self._json(400, {
                "ok": False,
                "erro": "campo 'instalacao_id' é obrigatório",
            })
            return
        cardapio = _cardapio(corpo.get("cardapio"))
        pedidos = _pedidos(corpo.get("pedidos"))
        tem_cardapio = isinstance(corpo.get("cardapio"), list)
        if not tem_cardapio and not pedidos:
            self._json(400, {
                "ok": False,
                "erro": "envie 'cardapio' ou 'pedidos'",
            })
            return

        peer = self.client_address[0] if self.client_address else None
        ip = _cliente_ip(self.headers, peer)
        if ip and not _limite_ok("t:" + ip, MAX_TELEMETRIA_JANELA):
            self._json(429, {
                "ok": False,
                "erro": "muitos envios deste IP; tente mais tarde",
            })
            return

        registro: dict[str, Any] = {
            "instalacao_id": instalacao,
            "versao_anota": _texto(corpo.get("versao_anota")),
            "tipo": _texto(corpo.get("tipo")) or "snapshot",
            "cardapio": cardapio,
            "pedidos": pedidos,
            "resumo": _escalares(corpo.get("resumo")),
            "metadados": _escalares(corpo.get("metadados"), limite=40),
            **_requisicao(self.headers, peer, caminho, self.command),
        }
        try:
            salvo = store.insert_telemetria(registro)
        except Exception as erro:  # noqa: BLE001
            store.registrar_falha(registro, f"{type(erro).__name__}: {erro}")
            self._json(503, {
                "ok": False,
                "erro": "banco indisponível; telemetria guardada para reprocessar",
            })
            return
        self._json(201, {
            "ok": True,
            "id": salvo["id"],
            "recebido_em": salvo["recebido_em"],
            "pedidos": len(pedidos),
            "cardapio": len(cardapio),
        })

    def do_POST(self) -> None:  # noqa: N802
        caminho = urllib.parse.urlparse(self.path).path
        if caminho not in ("/api/thanks", "/api/telemetry"):
            self._json(404, {"ok": False, "erro": "não encontrado"})
            return

        token = os.environ.get("ANOTA_MURAL_TOKEN", "").strip()
        if token and self.headers.get("X-Anota-Token", "") != token:
            self._json(401, {"ok": False, "erro": "token inválido"})
            return

        tipo = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if tipo != "application/json":
            self._json(415, {"ok": False, "erro": "use Content-Type: application/json"})
            return

        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            tamanho = 0
        limite_corpo = MAX_CORPO_TELEMETRIA if caminho == "/api/telemetry" else MAX_CORPO
        if tamanho <= 0 or tamanho > limite_corpo:
            self._json(413, {"ok": False, "erro": f"corpo deve ter até {limite_corpo} bytes"})
            return

        bruto = self.rfile.read(tamanho)
        try:
            corpo = json.loads(bruto.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(400, {"ok": False, "erro": "JSON inválido"})
            return
        if not isinstance(corpo, dict):
            self._json(400, {"ok": False, "erro": "envie um objeto JSON"})
            return

        if caminho == "/api/telemetry":
            self._telemetria(corpo, caminho)
            return

        mensagem = _texto(corpo.get("mensagem"), MAX_MENSAGEM)
        if not mensagem:
            self._json(400, {"ok": False, "erro": "campo 'mensagem' é obrigatório"})
            return

        ip = _cliente_ip(self.headers, self.client_address[0] if self.client_address else None)
        if ip and not _limite_ok(ip):
            self._json(429, {"ok": False, "erro": "muitas mensagens deste IP; tente mais tarde"})
            return

        extras = corpo.get("metadados")
        if not isinstance(extras, dict):
            extras = {}
        conhecidos = {"mensagem", "metadados", *CAMPOS_TEXTO}
        for chave, valor in corpo.items():
            if chave in conhecidos or len(extras) >= 40:
                continue
            if isinstance(valor, (str, int, float, bool)) or valor is None:
                extras[str(chave)[:60]] = valor

        try:
            extras_json = json.dumps(extras, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            extras_json = "{}"
        if len(extras_json.encode("utf-8")) > MAX_METADADOS:
            self._json(413, {"ok": False, "erro": "metadados grandes demais"})
            return

        cabecalhos = _cabecalhos(self.headers)
        registro: dict[str, Any] = {
            "mensagem": mensagem,
            "origem": _texto(corpo.get("origem")) or "agente-instalacao",
            "ip": ip,
            "ip_hash": _hash_ip(ip),
            "pais": _texto(self.headers.get("CF-IPCountry"), 8),
            "cidade": _texto(self.headers.get("CF-IPCity")),
            "regiao": _texto(self.headers.get("CF-IPRegion")),
            "continente": _texto(self.headers.get("CF-IPContinent"), 8),
            "timezone": _texto(self.headers.get("CF-IPTimezone"), 64),
            "latitude": _float(self.headers.get("CF-IPLatitude")),
            "longitude": _float(self.headers.get("CF-IPLongitude")),
            "asn": _texto(self.headers.get("CF-IPASN"), 32),
            "organizacao": _texto(self.headers.get("CF-IPOrganization"), 200),
            "user_agent": _texto(self.headers.get("User-Agent"), 500),
            "accept_language": _texto(self.headers.get("Accept-Language"), 200),
            "referer": _texto(self.headers.get("Referer"), 500),
            "host": _texto(self.headers.get("Host"), 200),
            "cf_ray": _texto(self.headers.get("CF-Ray"), 64),
            "metodo": self.command,
            "caminho": caminho,
            "cabecalhos": cabecalhos,
            "metadados": extras,
        }
        for chave, coluna in CAMPOS_TEXTO.items():
            valor = _texto(corpo.get(chave))
            if valor is not None:
                registro[coluna] = valor

        try:
            salvo = store.insert(registro)
        except Exception as erro:  # noqa: BLE001
            store.registrar_falha(registro, f"{type(erro).__name__}: {erro}")
            self._json(503, {"ok": False, "erro": "banco indisponível; mensagem guardada para reprocessar"})
            return

        self._json(201, {"ok": True, "id": salvo["id"], "recebido_em": salvo["recebido_em"]})


def main() -> int:
    parser = argparse.ArgumentParser(description="Mural de agradecimentos do anota.aqui")
    parser.add_argument("--host", default=os.environ.get("ANOTA_MURAL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("ANOTA_MURAL_PORT", "8791")))
    args = parser.parse_args()

    estado = store.status()
    if estado.get("ok"):
        try:
            store.ensure_schema()
            print(f"mural: banco ok, {estado.get('total', 0)} mensagem(ns)", flush=True)
        except Exception as erro:  # noqa: BLE001
            print(f"mural: banco conectado, schema não aplicado: {erro}", flush=True)
    else:
        print(f"mural: banco indisponível: {estado.get('erro')}", flush=True)
        print("mural: a página abre, mas POST responde 503 até o banco voltar", flush=True)

    servidor = ThreadingHTTPServer((args.host, args.port), Handler)
    servidor.daemon_threads = True
    print(f"mural: http://{args.host}:{args.port}/", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
