"""Database access: SQLite for local dev, Postgres (Supabase) when DATABASE_URL is set.

Application SQL is written once with `?` placeholders. For Postgres the placeholders are
translated to `%s` and rows are returned as dict-like objects that also allow `row[0]`,
so the same code runs on both engines.
"""

from __future__ import annotations

import atexit
import contextlib
import sqlite3
import threading
from pathlib import Path
from typing import Any

try:  # psycopg is only needed when DATABASE_URL is configured
    import psycopg
    from psycopg_pool import ConnectionPool

    _PG_ERRORS: tuple[type[BaseException], ...] = (psycopg.errors.IntegrityError,)
except ImportError:  # pragma: no cover - local SQLite-only installs
    psycopg = None  # type: ignore[assignment]
    ConnectionPool = None  # type: ignore[assignment,misc]
    _PG_ERRORS = ()

IntegrityError: tuple[type[BaseException], ...] = (sqlite3.IntegrityError, *_PG_ERRORS)


class Row(dict):
    """dict row that also supports positional access like sqlite3.Row."""

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


def _row_factory(cursor: Any) -> Any:
    names = [c.name for c in (cursor.description or [])]

    def make(values: Any) -> Row:
        return Row(zip(names, values, strict=False))

    return make


def normalize_dsn(url: str) -> str:
    """Accept postgres:// URLs (Supabase shows both spellings)."""
    url = url.strip()
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://") :]
    return url


class PgConnection:
    """Minimal sqlite3-like facade over a pooled psycopg connection."""

    def __init__(self, pool: Any) -> None:
        self._pool = pool
        self._conn = pool.getconn()

    @staticmethod
    def _translate(sql: str) -> str:
        return sql.replace("%", "%%").replace("?", "%s")

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> Any:
        cur = self._conn.cursor(row_factory=_row_factory)
        cur.execute(self._translate(sql), tuple(params))
        return cur

    def executescript(self, script: str) -> None:
        # No parameters -> psycopg sends this as a simple multi-statement query.
        with self._conn.cursor() as cur:
            cur.execute(script.replace("%", "%%"), prepare=False)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def __enter__(self) -> PgConnection:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if exc_type is None:
            self._conn.commit()
        else:
            self._conn.rollback()

    def close(self) -> None:
        if self._conn is not None:
            conn, self._conn = self._conn, None
            self._pool.putconn(conn)


class Database:
    """Factory for connections. `kind` is "postgres" or "sqlite"."""

    def __init__(self, *, sqlite_path: str | Path | None, database_url: str = "") -> None:
        self.dsn = normalize_dsn(database_url) if database_url.strip() else ""
        self.kind = "postgres" if self.dsn else "sqlite"
        self.sqlite_path = Path(sqlite_path) if sqlite_path else None
        self._pool: Any = None
        self._pool_lock = threading.Lock()
        if self.kind == "postgres" and psycopg is None:
            raise RuntimeError("DATABASE_URL is set but psycopg is not installed")
        if self.kind == "sqlite":
            if self.sqlite_path is None:
                raise ValueError("sqlite_path is required when DATABASE_URL is not set")
            self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def is_postgres(self) -> bool:
        return self.kind == "postgres"

    def _get_pool(self) -> Any:
        if self._pool is None:
            with self._pool_lock:
                if self._pool is None:
                    pool = ConnectionPool(
                        self.dsn,
                        min_size=0,
                        max_size=4,
                        # Serverless instances freeze between requests and the pooler drops idle
                        # sessions, so test a connection before handing it out and recycle often.
                        check=ConnectionPool.check_connection,
                        max_idle=60,
                        max_lifetime=300,
                        # prepare_threshold=None keeps this safe behind Supabase's
                        # transaction pooler (pgbouncer), which has no prepared statements.
                        kwargs={"prepare_threshold": None, "connect_timeout": 15},
                        open=False,
                    )
                    pool.open()
                    self._pool = pool
                    atexit.register(self.close)
        return self._pool

    def connect(self) -> Any:
        if self.is_postgres:
            return PgConnection(self._get_pool())
        conn = sqlite3.connect(str(self.sqlite_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=30000;")
        return conn

    def close(self) -> None:
        if self._pool is not None:
            with contextlib.suppress(Exception):
                self._pool.close()
            self._pool = None
