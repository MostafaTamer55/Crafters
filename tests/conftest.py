"""Run the whole suite against Postgres by exporting TEST_DATABASE_URL.

Without it the tests use a temporary SQLite file per test (the default). With it, every test
starts from an empty `public` schema on the given database, so SQLite and Postgres are held to
the same behaviour.
"""

from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True)
def _database_backend(monkeypatch: pytest.MonkeyPatch):
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        monkeypatch.delenv("DATABASE_URL", raising=False)
        yield
        return

    import psycopg

    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    monkeypatch.setenv("DATABASE_URL", url)
    yield
