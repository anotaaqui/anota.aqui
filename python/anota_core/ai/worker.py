"""Worker de triagem por LLM para mensagens pendentes."""

from __future__ import annotations

import time
from pathlib import Path

from ..db import open_db, transaction
from . import deepseek
from .settings import get, get_key, ready


def _now() -> int:
    return int(time.time() * 1000)


def run_forever(db_path: str | Path) -> None:
    while True:
        conn = open_db(db_path)
        try:
            if not ready(conn):
                time.sleep(10)
                continue

            rows = [
                dict(row)
                for row in conn.execute(
                    """SELECT id, direction, body FROM whatsapp_messages
                       WHERE llm_status = 'pending'
                       ORDER BY created_at ASC LIMIT 20"""
                )
            ]
            if not rows:
                time.sleep(5)
                continue

            settings = get(conn)
            try:
                api_key = get_key(conn)
                results = deepseek.classify(settings, api_key, rows)
            except Exception as error:  # noqa: BLE001
                message = str(error)[:300]
                with transaction(conn):
                    conn.execute(
                        "UPDATE ai_settings SET last_error = ?, updated_at = ? WHERE id = 1",
                        (message, _now()),
                    )
                    for row in rows:
                        conn.execute(
                            """UPDATE whatsapp_messages
                               SET llm_status = 'error', llm_error = ?, llm_at = ?
                               WHERE id = ?""",
                            (message, _now(), row["id"]),
                        )
                print(f"[ia] falha na triagem: {message}", flush=True)
                time.sleep(15)
                continue

            with transaction(conn):
                for row in rows:
                    result = results.get(row["id"])
                    if result is None:
                        conn.execute(
                            """UPDATE whatsapp_messages
                               SET llm_status = 'error', llm_error = 'sem classificação',
                                   llm_at = ?
                               WHERE id = ?""",
                            (_now(), row["id"]),
                        )
                        continue
                    conn.execute(
                        """UPDATE whatsapp_messages
                           SET kind = ?, sentiment = ?, summary = ?, needs_attention = ?,
                               confidence = ?, classifier = 'llm', llm_status = 'done',
                               llm_error = NULL, llm_summary = ?, llm_at = ?
                           WHERE id = ?""",
                        (
                            result["kind"],
                            result["sentiment"],
                            result["summary"] or row["body"][:140],
                            1 if result["needs_attention"] else 0,
                            result["confidence"],
                            result["summary"],
                            _now(),
                            row["id"],
                        ),
                    )
                conn.execute(
                    "UPDATE ai_settings SET last_error = NULL, last_run_at = ?, updated_at = ? WHERE id = 1",
                    (_now(), _now()),
                )
            print(f"[ia] {len(rows)} mensagem(ns) triadas pelo LLM", flush=True)
        except Exception as error:  # noqa: BLE001
            print(f"[ia] erro no worker: {str(error)[:160]}", flush=True)
            time.sleep(5)
        finally:
            conn.close()
        time.sleep(2)
