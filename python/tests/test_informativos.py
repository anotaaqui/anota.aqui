from __future__ import annotations

import json
from pathlib import Path

from anota_core import informativos
from anota_core.db import migrate, open_db


def _db(tmp_path: Path):
    conn = open_db(tmp_path / "informativos.sqlite")
    migrate(conn)
    return conn


def test_parse_e_filtros():
    meta, corpo = informativos._parse(
        "---\ntitle: Oi\ndate: 2026-12-04\nexpires: 2027-01-01\n---\n# T\n\n**x**\n"
    )
    assert meta["title"] == "Oi"
    assert informativos._limpar(corpo) == "T\nx"
    assert informativos._ativo({"date": "2026-12-04"}, 1_800_000_000)
    assert not informativos._ativo({"expires": "2020-01-01"}, 1_800_000_000)
    assert not informativos._ativo({"date": "2030-01-01"}, 1_800_000_000)
    assert informativos._e_informativo({"type": "file", "name": "2026-12-04-a.md"})
    assert not informativos._e_informativo({"type": "file", "name": "_modelo.md"})
    assert not informativos._e_informativo({"type": "file", "name": "README.md"})


def test_sync_cria_uma_vez_e_ignora_expirado(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    estado = tmp_path / "informativos.json"
    monkeypatch.setattr(informativos, "_estado_path", lambda: estado)

    listagem = [
        {"type": "file", "name": "2026-12-04-aviso.md", "sha": "sha1",
         "download_url": "https://raw/aviso", "html_url": "https://github/aviso"},
        {"type": "file", "name": "2026-12-04-velho.md", "sha": "sha2",
         "download_url": "https://raw/velho", "html_url": "https://github/velho"},
        {"type": "file", "name": "README.md", "sha": "sha3",
         "download_url": "https://raw/readme", "html_url": "https://github/readme"},
    ]
    arquivos = {
        "https://raw/aviso": b"---\ntitle: Aviso\nseverity: info\n---\nCorpo do aviso.",
        "https://raw/velho": b"---\ntitle: Velho\nexpires: 2020-01-01\n---\nNao mostrar.",
        "https://raw/readme": b"# README",
    }

    def fake_get(url):
        if url.startswith("https://api.github.com/"):
            return 200, json.dumps(listagem).encode()
        return 200, arquivos[url]

    monkeypatch.setattr(informativos, "_get", fake_get)

    primeiro = informativos.sync(conn, force=True)
    assert primeiro["ok"] is True
    assert primeiro["novos"] == 1

    itens = conn.execute("SELECT title, body, ref FROM notifications").fetchall()
    assert len(itens) == 1
    assert itens[0]["title"] == "Aviso"
    assert itens[0]["ref"] == "informativo:sha1"
    assert itens[0]["body"] == "Corpo do aviso."

    segundo = informativos.sync(conn, force=True)
    assert segundo["novos"] == 0
    assert conn.execute("SELECT COUNT(*) AS n FROM notifications").fetchone()["n"] == 1

    terceiro = informativos.sync(conn, force=False)
    assert terceiro.get("pulado") is True
    conn.close()


def test_sync_sem_repositorio_nao_falha(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    monkeypatch.setattr(informativos, "_estado_path", lambda: tmp_path / "estado.json")
    monkeypatch.setattr(informativos, "_get", lambda url: (404, b""))
    resultado = informativos.sync(conn, force=True)
    assert resultado["ok"] is True
    assert resultado["novos"] == 0
    conn.close()
