from __future__ import annotations

import json
from pathlib import Path

from anota_core import informativos, telemetria
from anota_core.db import migrate, open_db

URL = "https://exemplo.test/api/telemetry"
AGORA = 1_800_000_000


def _db(tmp_path: Path):
    conn = open_db(tmp_path / "telemetria.sqlite")
    migrate(conn)
    return conn


def _seed(conn) -> None:
    conn.execute(
        """INSERT INTO categories
           (id, name, slug, sort, active, created_at, updated_at)
           VALUES ('c1', 'Pratos', 'pratos', 0, 1, ?, ?)""",
        (AGORA, AGORA),
    )
    conn.execute(
        """INSERT INTO items
           (id, category_id, name, description, price_cents, station_id,
            active, sort, image_path, created_at, updated_at)
           VALUES ('i1', 'c1', 'Lasanha', NULL, 2700, NULL, 1, 0, NULL, ?, ?)""",
        (AGORA, AGORA),
    )
    conn.execute(
        """INSERT INTO customers
           (id, name, phone_e164, notes, marketing_opt_in, created_at, updated_at)
           VALUES ('cu1', 'Cliente', '+5511999999999', NULL, 0, ?, ?)""",
        (AGORA, AGORA),
    )
    conn.execute(
        """INSERT INTO orders
           (id, number, customer_id, channel, status, subtotal_cents,
            delivery_fee_cents, discount_cents, total_cents, payment_status,
            created_at, updated_at)
           VALUES ('o1', 1, 'cu1', 'panel', 'in_production', 2700, 0, 0, 2700,
                   'pending', ?, ?)""",
        (AGORA, AGORA),
    )
    conn.execute(
        """INSERT INTO order_items
           (id, order_id, item_id, name_snapshot, unit_price_cents, qty,
            notes, station_id, status, created_at)
           VALUES ('oi1', 'o1', 'i1', 'Lasanha', 2700, 2, NULL, NULL,
                   'pending', ?)""",
        (AGORA,),
    )
    conn.commit()


def _anuncio(tmp_path: Path, monkeypatch, url: str | None = URL) -> None:
    estado = tmp_path / "informativos.json"
    conteudo = {"anuncios": {"url_para_telemetria": url}} if url else {}
    estado.write_text(json.dumps(conteudo), encoding="utf-8")
    monkeypatch.setattr(informativos, "_estado_path", lambda: estado)


def test_sem_consentimento_nao_envia(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    _seed(conn)
    _anuncio(tmp_path, monkeypatch)
    chamadas = []
    monkeypatch.setattr(telemetria, "_post", lambda url, corpo: chamadas.append(corpo) or (201, b"{}"))

    resultado = telemetria.enviar(conn, force=True)
    assert resultado["ok"] is False
    assert resultado["motivo"] == "sem consentimento"
    assert chamadas == []
    conn.close()


def test_consentimento_envia_cardapio_e_pedidos(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    _seed(conn)
    _anuncio(tmp_path, monkeypatch)
    chamadas = []

    def fake_post(url, corpo):
        chamadas.append((url, corpo))
        return 201, b'{"ok": true}'

    monkeypatch.setattr(telemetria, "_post", fake_post)
    telemetria.consentir(conn, True, origem="teste")

    resultado = telemetria.enviar(conn, force=True)
    assert resultado["ok"] is True
    assert resultado["enviado"] is True
    assert len(chamadas) == 1
    url, corpo = chamadas[0]
    assert url == URL
    assert corpo["consentimento"] is True
    assert corpo["instalacao_id"]
    assert corpo["cardapio"] == [
        {"nome": "Lasanha", "categoria": "Pratos", "preco_centavos": 2700}
    ]
    assert corpo["pedidos"][0]["numero"] == 1
    assert corpo["pedidos"][0]["itens"] == [{"prato": "Lasanha", "quantidade": 2}]
    assert corpo["resumo"]["pedidos"] == 1
    assert "cliente" not in json.dumps(corpo).lower()

    segunda = telemetria.enviar(conn, force=True)
    assert segunda.get("nada_novo") is True
    assert len(chamadas) == 1
    conn.close()


def test_cardapio_so_muda_quando_muda(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    _seed(conn)
    _anuncio(tmp_path, monkeypatch)
    chamadas = []
    monkeypatch.setattr(
        telemetria,
        "_post",
        lambda url, corpo: chamadas.append(corpo) or (201, b"{}"),
    )
    telemetria.consentir(conn, True)
    telemetria.enviar(conn, force=True)

    # pedido novo sem mudar o cardápio
    conn.execute(
        """INSERT INTO orders
           (id, number, customer_id, channel, status, subtotal_cents,
            delivery_fee_cents, discount_cents, total_cents, payment_status,
            created_at, updated_at)
           VALUES ('o2', 2, 'cu1', 'panel', 'in_production', 2700, 0, 0, 2700,
                   'pending', ?, ?)""",
        (AGORA + 60, AGORA + 60),
    )
    conn.execute(
        """INSERT INTO order_items
           (id, order_id, item_id, name_snapshot, unit_price_cents, qty,
            notes, station_id, status, created_at)
           VALUES ('oi2', 'o2', 'i1', 'Lasanha', 2700, 1, NULL, NULL,
                   'pending', ?)""",
        (AGORA + 60,),
    )
    conn.commit()

    resultado = telemetria.enviar(conn, force=True)
    assert resultado["enviado"] is True
    assert "cardapio" not in chamadas[-1]
    assert [p["numero"] for p in chamadas[-1]["pedidos"]] == [2]
    conn.close()


def test_revogar_consentimento_para_o_envio(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    _seed(conn)
    _anuncio(tmp_path, monkeypatch)
    chamadas = []
    monkeypatch.setattr(
        telemetria,
        "_post",
        lambda url, corpo: chamadas.append(corpo) or (201, b"{}"),
    )
    telemetria.consentir(conn, True)
    telemetria.consentir(conn, False)

    resultado = telemetria.enviar(conn, force=True)
    assert resultado["ok"] is False
    assert chamadas == []
    assert telemetria.status(conn)["consentimento"] is False
    conn.close()


def test_sem_endereco_no_anuncio_nao_envia(tmp_path, monkeypatch):
    conn = _db(tmp_path)
    _seed(conn)
    _anuncio(tmp_path, monkeypatch, url=None)
    monkeypatch.setattr(telemetria, "_post", lambda url, corpo: (201, b"{}"))
    telemetria.consentir(conn, True)

    resultado = telemetria.enviar(conn, force=True)
    assert resultado["ok"] is False
    assert resultado["motivo"] == "endereco de telemetria nao configurado"
    conn.close()
