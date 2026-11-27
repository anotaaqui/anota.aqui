"""Banco SQLite e migrações."""

from __future__ import annotations

import sqlite3
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

if getattr(sys, "frozen", False):
    SCHEMA_DIR = Path(__file__).resolve().parent / "schema"
else:
    SCHEMA_DIR = Path(__file__).resolve().parents[2] / "core" / "schema"


@dataclass(frozen=True, slots=True)
class Migration:
    version: int
    file: str
    sql: str


def open_db(path: str | Path = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    if str(path) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    return conn


def load_migrations(schema_dir: Path = SCHEMA_DIR) -> list[Migration]:
    migrations: list[Migration] = []
    for file in sorted(schema_dir.glob("*.sql")):
        version = int(file.name.split("_", 1)[0])
        migrations.append(Migration(version, file.name, file.read_text(encoding="utf-8")))
    return migrations


def migrate(conn: sqlite3.Connection, migrations: list[Migration] | None = None) -> int:
    migrations = migrations or load_migrations()
    has_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
    ).fetchone()
    applied = set()
    if has_table:
        applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}

    count = 0
    for migration in sorted(migrations, key=lambda item: item.version):
        if migration.version in applied:
            continue
        conn.executescript(migration.sql)
        applied.add(migration.version)
        count += 1
    return count


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[None]:
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def make_test_db() -> sqlite3.Connection:
    conn = open_db(":memory:")
    migrate(conn)
    return conn
