"""PROMPT 55C 0.1 — legacy sensitivity_level medium maps to mode all (fail-first)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import create_engine
from sqlmodel import Session, SQLModel, select

import database
from lib.services.sensitivity_profile import (
    mode_from_legacy_level,
    resolve_sensitivity_fields,
)
from models import SkinProfile, User


def test_mode_from_legacy_medium_is_all():
    assert mode_from_legacy_level("medium") == "all"
    assert mode_from_legacy_level("moderate") == "all"
    assert mode_from_legacy_level("متوسطة") == "all"


def test_resolve_legacy_medium_derives_all_and_high():
    mode, triggers, level = resolve_sensitivity_fields(sensitivity_level="medium")
    assert mode == "all"
    assert triggers == []
    assert level == "high"


def test_migration_lists_include_medium_none_to_all_fix():
    pg = database.lightweight_migration_statements(sqlite=False)
    lite = database.lightweight_migration_statements(sqlite=True)
    # Counts follow SCAN-1 additive migrations (see test_prompt52_migrations).
    assert len(pg) == 42
    assert len(lite) == 41

    def _has_medium_fix(stmts: list[str]) -> bool:
        for s in stmts:
            low = " ".join(s.lower().split())
            if (
                "sensitivity_level" in low
                and "'medium'" in low
                and "sensitivity_mode" in low
                and "sensitivity_mode = 'none'" in low
                and "sensitivity_mode = 'all'" in low
            ):
                return True
        return False

    assert _has_medium_fix(pg), "PG list missing medium+none -> all UPDATE"
    assert _has_medium_fix(lite), "SQLite list missing medium+none -> all UPDATE"


def test_medium_none_row_fixed_by_migrations(tmp_path):
    """Idempotent data fix: medium + mode none => mode all, triggers cleared."""
    eng = create_engine(
        f"sqlite:///{tmp_path / 'medium_fix.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(eng)
    database.run_migration_statements(
        database.lightweight_migration_statements(sqlite=True),
        engine_=eng,
    )
    with Session(eng) as s:
        user = User(
            full_name="Med Fix",
            email="med-fix@example.com",
            hashed_password="x",
            birth_date=date(1995, 1, 1),
            city="Cairo",
        )
        s.add(user)
        s.commit()
        s.refresh(user)
        # Simulate a 55A-backfilled row: level left as medium, mode set to none.
        profile = SkinProfile(
            user_id=user.user_id,
            skin_type="oily",
            sensitivity_level="medium",
            sensitivity_mode="none",
            sensitivity_triggers=["fragrance"],
        )
        s.add(profile)
        s.commit()

    database.run_migration_statements(
        database.lightweight_migration_statements(sqlite=True),
        engine_=eng,
    )
    with Session(eng) as s:
        row = s.exec(select(SkinProfile)).first()
        assert row is not None
        assert row.sensitivity_mode == "all"
        assert list(row.sensitivity_triggers or []) == []
