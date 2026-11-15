"""PROMPT 52 — startup migrations: one transaction per statement, loud failures.

On Postgres one failed statement used to abort the shared transaction and
silently skip every later statement.
"""

from __future__ import annotations

import hashlib
import logging
from contextlib import contextmanager
from datetime import date

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlmodel import Session, SQLModel, select

import database
from models import User


class _FakeConn:
    def __init__(self, log: list[str], fail_on: str):
        self._log = log
        self._fail_on = fail_on

    def execute(self, stmt):
        sql = str(stmt)
        self._log.append(sql)
        if self._fail_on in sql:
            raise RuntimeError("boom")


class _FakeEngine:
    def __init__(self, fail_on: str):
        self.begins = 0
        self.executed: list[str] = []
        self._fail_on = fail_on

    @contextmanager
    def begin(self):
        self.begins += 1
        yield _FakeConn(self.executed, self._fail_on)


def test_each_statement_has_its_own_transaction_and_later_ones_still_run():
    eng = _FakeEngine(fail_on="BROKEN")
    ok, failed = database.run_migration_statements(
        ["SELECT 1", "BROKEN STATEMENT", "SELECT 3"], engine_=eng
    )
    assert eng.begins == 3
    assert eng.executed == ["SELECT 1", "BROKEN STATEMENT", "SELECT 3"]
    assert (ok, failed) == (2, 1)


def test_failure_is_logged_loudly_with_80_chars_and_error_class(caplog):
    caplog.set_level(logging.INFO)
    long_stmt = "BROKEN " + ("x" * 90) + " SECRETTAIL"
    database.run_migration_statements([long_stmt], engine_=_FakeEngine("BROKEN"))
    failures = [r for r in caplog.records if "migration failed" in r.getMessage()]
    assert failures and failures[0].levelno >= logging.WARNING
    msg = failures[0].getMessage()
    assert long_stmt[:80] in msg
    assert "RuntimeError" in msg
    assert "SECRETTAIL" not in msg


def test_summary_line(caplog):
    caplog.set_level(logging.INFO)
    database.run_migration_statements(
        ["SELECT 1", "BROKEN"], engine_=_FakeEngine("BROKEN"), summary=True
    )
    assert "migrations ok=1 failed=1" in caplog.text


def _sqlite_engine(tmp_path):
    return create_engine(f"sqlite:///{tmp_path / 'mig.sqlite'}")


def test_sqlite_injected_failure_later_statements_still_apply(tmp_path):
    eng = _sqlite_engine(tmp_path)
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE t (a INTEGER)"))
    ok, failed = database.run_migration_statements(
        [
            "ALTER TABLE t ADD COLUMN b VARCHAR",
            "THIS IS NOT SQL AT ALL",
            "ALTER TABLE t ADD COLUMN c VARCHAR",
        ],
        engine_=eng,
    )
    cols = {c["name"] for c in inspect(eng).get_columns("t")}
    assert {"a", "b", "c"} <= cols
    assert (ok, failed) == (2, 1)


def test_sqlite_duplicate_column_on_rerun_is_not_a_failure(tmp_path):
    eng = _sqlite_engine(tmp_path)
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE t (a INTEGER)"))
    stmts = ["ALTER TABLE t ADD COLUMN b VARCHAR"]
    assert database.run_migration_statements(stmts, engine_=eng) == (1, 0)
    assert database.run_migration_statements(stmts, engine_=eng) == (1, 0)


def test_statement_lists_unchanged():
    pg = database.lightweight_migration_statements(sqlite=False)
    lite = database.lightweight_migration_statements(sqlite=True)
    digest = lambda xs: hashlib.sha256("\n".join(xs).encode()).hexdigest()[:16]
    # Digests of the current statement lists (PROMPT 55A added sensitivity columns
    # + NULL-only backfill; PROMPT 55C medium data fix; see docs/TEST_CHANGES.md).
    assert (len(pg), digest(pg)) == (38, "ba7c9db2916538f2")
    assert (len(lite), digest(lite)) == (37, "212c67a62284c994")
    assert pg[-1] == (
        'UPDATE "user" SET email_verified = TRUE WHERE email_verified IS DISTINCT FROM TRUE '
        "AND verification_token IS NULL"
    )
    assert lite[-1] == (
        "UPDATE user SET email_verified = 1 WHERE email_verified = 0 "
        "AND verification_token IS NULL"
    )


def test_email_verified_update_behavior_unchanged_on_sqlite(tmp_path, monkeypatch):
    eng = _sqlite_engine(tmp_path)
    SQLModel.metadata.create_all(eng)
    with Session(eng) as s:
        s.add(
            User(
                email="old@example.com",
                full_name="Old",
                birth_date=date(2000, 1, 1), city="Cairo",
                hashed_password="x",
                email_verified=False,
            )
        )
        s.add(
            User(
                email="pending@example.com",
                full_name="Pending",
                birth_date=date(2000, 1, 1), city="Cairo",
                hashed_password="x",
                email_verified=False,
                verification_token="tok-123",
            )
        )
        s.commit()
    monkeypatch.setattr(database, "IS_SQLITE", True)
    database._apply_lightweight_migrations(engine_=eng)
    with Session(eng) as s:
        by_email = {u.email: u for u in s.exec(select(User)).all()}
    assert by_email["old@example.com"].email_verified is True
    assert by_email["pending@example.com"].email_verified is False
