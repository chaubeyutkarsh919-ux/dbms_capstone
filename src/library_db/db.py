"""SQLite database connection, initialization, and transaction helpers."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = PROJECT_ROOT / "sql"
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "library.db"


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys enabled and Row factory configured."""
    path_str = str(db_path)
    if path_str != ":memory:":
        Path(path_str).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path_str)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Execute a block inside an explicit IMMEDIATE transaction."""
    if conn.in_transaction:
        yield conn
        return
    conn.execute("BEGIN IMMEDIATE;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def init_db(db_path: Path | str = DEFAULT_DB_PATH, *, seed: bool = True) -> sqlite3.Connection:
    """Create schema, triggers, views, and optional seed data; returns open connection."""
    conn = get_connection(db_path)
    schema_sql = (SQL_DIR / "01_schema.sql").read_text(encoding="utf-8")
    triggers_views_sql = (SQL_DIR / "02_triggers_and_views.sql").read_text(encoding="utf-8")
    conn.executescript(schema_sql)
    conn.executescript(triggers_views_sql)
    if seed:
        seed_sql = (SQL_DIR / "03_seed_data.sql").read_text(encoding="utf-8")
        conn.executescript(seed_sql)
    conn.commit()
    return conn
