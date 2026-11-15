"""Shared fixtures for Nadara Core integration tests.

Uses an in-memory SQLite DB and mocks Gemini + outbound email so the suite
runs offline and never touches production.
"""

from __future__ import annotations

import os
from typing import Generator

# Must be set BEFORE importing database / ai_service / main.
os.environ.setdefault("GEMINI_API_KEY", "test-dummy-key-not-real")
os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

import database as db_module

# Shared in-memory DB across connections (required for TestClient threads).
TEST_ENGINE = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
db_module.engine = TEST_ENGINE
db_module.DATABASE_URL = "sqlite://"
db_module.IS_SQLITE = True

from database import get_session  # noqa: E402
from main import app, limiter  # noqa: E402

# SlowAPI rate limits are not useful in unit/integration tests.
limiter.enabled = False


def _override_get_session() -> Generator[Session, None, None]:
    with Session(TEST_ENGINE) as session:
        yield session


app.dependency_overrides[get_session] = _override_get_session


@pytest.fixture(autouse=True)
def _reset_db() -> Generator[None, None, None]:
    SQLModel.metadata.drop_all(TEST_ENGINE)
    SQLModel.metadata.create_all(TEST_ENGINE)
    from lib.services.points_service import (
        seed_points_rules,
        seed_rewards_placeholders,
    )

    with Session(TEST_ENGINE) as s:
        seed_points_rules(s)
        seed_rewards_placeholders(s)
    yield
    SQLModel.metadata.drop_all(TEST_ENGINE)


@pytest.fixture(autouse=True)
def _mock_outbound(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _ok_email(*_a, **_k) -> bool:
        return True

    monkeypatch.setattr(
        "lib.auth_email_routes.send_verification_email", _ok_email
    )
    monkeypatch.setattr(
        "lib.auth_email_routes.send_reset_password_email", _ok_email
    )
    monkeypatch.setattr(
        "lib.services.email_service.send_verification_email", _ok_email
    )
    monkeypatch.setattr(
        "lib.services.email_service.send_reset_password_email", _ok_email
    )

    def _fake_analyze_ingredients(ingredients_text: str = "", *_a, **_k) -> dict:
        # PROMPT 26: no product alternatives from Gemini.
        from lib.services.sensitivity_triggers import apply_sensitivity_postprocess

        blob = (ingredients_text or "").casefold()
        harmful: list[dict] = []
        if "fragrance" in blob or "parfum" in blob:
            harmful.append({"name": "Fragrance", "reason": "irritant"})
        if "alcohol denat" in blob:
            harmful.append({"name": "Alcohol Denat", "reason": "drying"})
        raw = {
            "safety_score": 5 if harmful else 8,
            "skin_type_compatibility": not bool(harmful),
            "harmful_ingredients": harmful,
            "medical_verdict": "",
            "natural_tip": "",
            "recommended_alternatives": [],
        }
        # analyze_ingredients(text, skin, lang, age, country, name, level, mode, triggers)
        level = _k.get("sensitivity_level", _a[5] if len(_a) >= 6 else "low")
        mode = _k.get("sensitivity_mode", _a[6] if len(_a) >= 7 else None)
        triggers = _k.get("sensitivity_triggers", _a[7] if len(_a) >= 8 else None)
        from lib.services.sensitivity_profile import resolve_sensitivity_fields

        try:
            resolved_mode, resolved_triggers, _ = resolve_sensitivity_fields(
                sensitivity_mode=mode,
                sensitivity_triggers=triggers,
                sensitivity_level=level,
            )
        except Exception:
            resolved_mode, resolved_triggers = "none", []
        lang = _k.get("language") or (_a[1] if len(_a) >= 2 else "ar")
        return apply_sensitivity_postprocess(
            raw,
            ingredients_text,
            mode=resolved_mode,
            triggers=resolved_triggers,
            language=str(lang or "ar"),
        )

    def _fake_routine(*_a, **_k) -> dict:
        return {
            "morning_steps": ["غسول", "مرطب", "واقي شمس"],
            "night_steps": ["غسول", "سيروم", "مرطب"],
            "expert_advice": "نصيحة تجريبية",
            "missing_essential_steps": [],
        }

    def _fake_face(*_a, **_k) -> dict:
        return {
            "acne_score": 4,
            "pigmentation_score": 5,
            "radiance_score": 6,
            "overall_score": 5,
            "advice": "نصيحة وجه",
            "concerns": ["acne"],
            "estimated_skin_age": 28,
        }

    def _fake_treatment(*_a, **_k) -> dict:
        return {
            "course_title": "كورس تجريبي",
            "focus": "تهدئة",
            "products": [
                {
                    "product_name": "Calm Cream",
                    "brand": "Ciloria",
                    "reason": "لطيف",
                }
            ],
            "duration_days": 15,
        }

    monkeypatch.setattr("main.analyze_ingredients", _fake_analyze_ingredients)
    monkeypatch.setattr("main.generate_skin_routine", _fake_routine)
    monkeypatch.setattr("main.generate_routine_from_owned_products", _fake_routine)
    monkeypatch.setattr("main.analyze_face_skin", _fake_face)
    monkeypatch.setattr("main.recommend_treatment_course", _fake_treatment)
    monkeypatch.setattr(
        "main.conflict_checker_service.check_products",
        lambda *_a, **_k: [],
    )


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def session() -> Generator[Session, None, None]:
    with Session(TEST_ENGINE) as s:
        yield s
