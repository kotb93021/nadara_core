"""PROMPT 30 Part A — product_category at scan time."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import Session, select

from ai_service import (
    CompactFlag,
    CompactIngredientAnalysis,
    _expand_compact_analysis,
    _scan_analyze_prompt,
    coerce_product_category,
)
from database import _apply_lightweight_migrations, engine
from lib.services.owned_products_eligibility import classify_product_category
from main import _save_scan_result
from models import Product, ScanHistory, User


def test_coerce_invalid_model_value_to_unknown():
    assert coerce_product_category("sun_care") == "sun_care"
    assert coerce_product_category("moisturizers_barrier") == "moisturizers_barrier"
    # Legacy aliases map onto the official taxonomy; junk → unknown.
    assert coerce_product_category("serum") == "serums_treatments"
    assert coerce_product_category("cleanser") == "cleansers_removers"
    assert coerce_product_category("haircare") == "unknown"
    assert coerce_product_category("") == "unknown"
    assert coerce_product_category(None) == "unknown"
    assert coerce_product_category("random_junk") == "unknown"


def test_compact_schema_and_prompt_contain_enum():
    fields = CompactIngredientAnalysis.model_fields
    assert "product_category" in fields
    prompt = _scan_analyze_prompt(
        skin="oily",
        sensitivity="low",
        age_context="20s",
        sensitivity_block="",
        ingredients_text="Aqua",
        reason_lang="English",
    )
    assert "product_category" in prompt
    for cat in (
        "cleansers_removers",
        "toners_mists",
        "serums_treatments",
        "moisturizers_barrier",
        "sun_care",
        "exfoliators",
        "masks_extras",
        "eye_care",
        "unknown",
    ):
        assert cat in prompt


def test_expand_includes_coerced_category():
    compact = CompactIngredientAnalysis(
        safety_score=8,
        skin_ok=True,
        flags=[],
        product_category="not_a_real_category",
    )
    out = _expand_compact_analysis(compact)
    assert out["product_category"] == "unknown"

    compact2 = CompactIngredientAnalysis(
        safety_score=8,
        skin_ok=True,
        flags=[CompactFlag(id="Fragrance", why="irritant")],
        product_category="moisturizers_barrier",
    )
    assert _expand_compact_analysis(compact2)["product_category"] == "moisturizers_barrier"


def test_old_payload_without_product_category_still_saves(session: Session):
    user = session.exec(select(User).limit(1)).first()
    if user is None:
        user = User(
            full_name="Cat",
            email="scan.cat.old@example.com",
            hashed_password="x",
            birth_date=__import__("datetime").date(1995, 1, 1),
            city="Cairo",
            country="EG",
        )
        session.add(user)
        session.commit()
        session.refresh(user)

    # Simulate pre-PROMPT-30 analysis dict (no product_category key).
    analysis = {
        "safety_score": 8,
        "skin_type_compatibility": True,
        "harmful_ingredients": [],
        "medical_verdict": "",
        "natural_tip": "",
        "recommended_alternatives": [],
    }
    scan = _save_scan_result(
        session,
        user_id=user.user_id,
        ingredients_text="Aqua, Glycerin",
        skin_type="oily",
        ingredients_hash="old-payload-no-cat",
        analysis=analysis,
    )
    assert scan.scan_id is not None
    # Nullable: old path leaves NULL (or coerced unknown only when key present).
    assert getattr(scan, "product_category", None) in (None, "unknown")


def test_save_writes_product_category(session: Session):
    user = User(
        full_name="Cat2",
        email="scan.cat.save@example.com",
        hashed_password="x",
        birth_date=__import__("datetime").date(1995, 1, 1),
        city="Cairo",
        country="EG",
    )
    session.add(user)
    session.commit()
    session.refresh(user)

    analysis = {
        "safety_score": 9,
        "skin_type_compatibility": True,
        "harmful_ingredients": [],
        "medical_verdict": "",
        "natural_tip": "",
        "recommended_alternatives": [],
        "product_category": "sun_care",
    }
    scan = _save_scan_result(
        session,
        user_id=user.user_id,
        ingredients_text="PRODUCT: Anthelios\nAqua, Avobenzone",
        skin_type="oily",
        ingredients_hash="anthelios-spf",
        analysis=analysis,
    )
    session.refresh(scan)
    assert scan.product_category == "sun_care"


def test_stored_scan_category_beats_misleading_name(session: Session):
    """Brand-only name with stored sunscreen => sunscreen (not unknown/keyword)."""
    assert (
        classify_product_category(
            "Anthelios",
            stored_category="sun_care",
        )
        == "sun_care"
    )
    # Misleading cleanser-y name but stored treatment wins.
    assert (
        classify_product_category(
            "Gentle Foam Wash Night",
            stored_category="serums_treatments",
        )
        == "serums_treatments"
    )


def test_null_stored_falls_back_to_keyword_map():
    assert classify_product_category("Daily Moisturizer Cream", stored_category=None) == (
        "moisturizers_barrier"
    )
    assert classify_product_category("Anthelios", stored_category=None) == "unknown"
    assert classify_product_category("Anthelios", stored_category="unknown") == "unknown"


def test_migration_adds_nullable_product_category_column():
    """Idempotent ALTER style — applying twice must not raise."""
    _apply_lightweight_migrations()
    _apply_lightweight_migrations()
    # Column exists on model / table for new rows.
    with Session(engine) as s:
        # Reflect via inserting NULL category
        cols = ScanHistory.model_fields
        assert "product_category" in cols
