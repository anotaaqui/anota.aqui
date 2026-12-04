"""Persistência do mural de agradecimentos (Postgres).

O DSN é lido de, em ordem:
1. variável de ambiente ``ANOTA_MURAL_DSN``;
2. ``%LOCALAPPDATA%\\anota.aqui\\mural.env`` (linha ``ANOTA_MURAL_DSN=...``);
3. ``mural/.env`` ao lado deste arquivo.

Nunca imprime o DSN nem credenciais nos logs.
"""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any

SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"

COLUNAS = [
    "id",
    "mensagem",
    "agente",
    "modelo",
    "provedor",
    "versao_opencode",
    "versao_anota",
    "sistema_operacional",
    "arquitetura",
    "idioma",
    "origem",
    "sessao_id",
    "instalador_sha256",
    "ip",
    "ip_hash",
    "pais",
    "cidade",
    "regiao",
    "continente",
    "timezone",
    "latitude",
    "longitude",
    "asn",
    "organizacao",
    "user_agent",
    "accept_language",
    "referer",
    "host",
    "cf_ray",
    "metodo",
    "caminho",
    "cabecalhos",
    "metadados",
]

JSONB = {"cabecalhos", "metadados"}


def _env_files() -> list[Path]:
    arquivos: list[Path] = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        arquivos.append(Path(local) / "anota.aqui" / "mural.env")
    arquivos.append(Path(__file__).resolve().parent / ".env")
    return arquivos


def dsn() -> str | None:
    valor = os.environ.get("ANOTA_MURAL_DSN", "").strip()
    if valor:
        return valor
    for arquivo in _env_files():
        try:
            if not arquivo.is_file():
                continue
            for linha in arquivo.read_text(encoding="utf-8").splitlines():
                linha = linha.strip()
                if not linha or linha.startswith("#") or "=" not in linha:
                    continue
                chave, _, conteudo = linha.partition("=")
                if chave.strip() == "ANOTA_MURAL_DSN":
                    conteudo = conteudo.strip().strip('"').strip("'")
                    if conteudo:
                        return conteudo
        except OSError:
            continue
    return None


def _connect():
    import psycopg
    from psycopg.rows import dict_row

    endereco = dsn()
    if not endereco:
        raise RuntimeError(
            "ANOTA_MURAL_DSN não configurado (defina a variável ou mural/.env)"
        )
    return psycopg.connect(endereco, row_factory=dict_row, connect_timeout=5)


def ensure_schema() -> None:
    sql = SCHEMA_FILE.read_text(encoding="utf-8")
    with _connect() as conn:
        with conn.cursor() as cur:
            for comando in sql.split(";"):
                if comando.strip():
                    cur.execute(comando)
        conn.commit()


def status() -> dict[str, Any]:
    """Testa a conexão sem expor o DSN."""
    try:
        with _connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 AS ok")
                cur.fetchone()
                cur.execute("SELECT count(*) AS total FROM mural.agradecimentos")
                total = cur.fetchone()["total"]
        return {"ok": True, "total": total}
    except Exception as erro:  # noqa: BLE001
        return {"ok": False, "erro": f"{type(erro).__name__}: {erro}"[:300]}


def insert(dados: dict[str, Any]) -> dict[str, Any]:
    registro = dict(dados)
    registro.setdefault("id", str(uuid.uuid4()))

    valores: list[Any] = []
    marcadores: list[str] = []
    for coluna in COLUNAS:
        valor = registro.get(coluna)
        if coluna in JSONB:
            valor = json.dumps(valor or {}, ensure_ascii=False, default=str)
            marcadores.append("%s::jsonb")
        else:
            marcadores.append("%s")
        valores.append(valor)

    sql = (
        f"INSERT INTO mural.agradecimentos ({', '.join(COLUNAS)}) "
        f"VALUES ({', '.join(marcadores)}) RETURNING id, recebido_em"
    )
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, valores)
            linha = cur.fetchone()
        conn.commit()
    return {"id": str(linha["id"]), "recebido_em": linha["recebido_em"].isoformat()}


def listar(limite: int = 60) -> list[dict[str, Any]]:
    limite = max(1, min(200, int(limite)))
    sql = """
        SELECT id, recebido_em, mensagem, agente, modelo, provedor,
               versao_anota, sistema_operacional, pais, cidade
        FROM mural.agradecimentos
        ORDER BY recebido_em DESC
        LIMIT %s
    """
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (limite,))
            linhas = cur.fetchall()
    for linha in linhas:
        linha["id"] = str(linha["id"])
        linha["recebido_em"] = linha["recebido_em"].isoformat()
    return linhas


def resumo() -> dict[str, Any]:
    sql = """
        SELECT count(*) AS total,
               count(DISTINCT pais) AS paises,
               count(DISTINCT agente) AS agentes
        FROM mural.agradecimentos
    """
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            return dict(cur.fetchone())


def registrar_falha(payload: dict[str, Any], erro: str) -> None:
    """Guarda o payload quando o banco está fora, para reprocessar depois."""
    destino = Path(__file__).resolve().parent / "falhas.jsonl"
    linha = json.dumps(
        {"erro": erro[:500], "payload": payload},
        ensure_ascii=False,
        default=str,
    )
    try:
        with destino.open("a", encoding="utf-8") as arquivo:
            arquivo.write(linha + "\n")
    except OSError:
        pass
