"""PROMPT 42A — routine-from-products v2 (taxonomy, candidates, goals, generate, chat).

Failing-tests-first; grows with each numbered item.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from ai_service import PRODUCT_CATEGORY_VALUES, coerce_product_category
from lib.services.ingredient_guidance import GUIDANCE_CATEGORIES
from lib.services.owned_products_eligibility import (
    REQUIRED_CORE,
    ROUTINE_CATEGORIES,
    classify_product_category,
    when_for_category,
)
from lib.services.routine_taxonomy import (
    CANONICAL_CATEGORIES,
    LEGACY_TO_CANONICAL,
    backfill_scan_product_categories,
    to_canonical_category,
    to_legacy_category,
)
from models import FaceScan, ScanHistory, User
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
)


OFFICIAL_8 = (
    "cleansers_removers",
    "toners_mists",
    "serums_treatments",
    "exfoliators",
    "moisturizers_barrier",
    "sun_care",
    "eye_care",
    "masks_extras",
)


def _paid(client, session, email: str) -> str:
    register_user(client, email=email)
    set_tier(session, email=email, tier="standard")
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


def _user_id(session, email: str) -> int:
    from sqlmodel import select

    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    return int(user.user_id)


def _seed_scan(
    session,
    user_id: int,
    *,
    label: str,
    safety_score: int = 8,
    skin_ok: bool = True,
    harmful: list | None = None,
    category: str | None = None,
    brand: str = "Brand",
    ingredients_extra: str = "Aqua, Glycerin",
) -> ScanHistory:
    row = ScanHistory(
        user_id=user_id,
        ingredients_text=f"PRODUCT: {label}\nBRAND: {brand}\n{ingredients_extra}",
        skin_type="oily",
        ingredients_hash=f"hash-{label}-{safety_score}-{category}",
        compatibility_score=safety_score / 10.0,
        safety_score=safety_score,
        skin_type_compatibility=skin_ok,
        harmful_ingredients=harmful or [],
        medical_verdict="",
        recommended_alternatives=[],
        natural_tip="",
        product_category=category,
        product_brand=brand,
        product_name=label,
        scan_date=datetime.utcnow(),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


# ---------------------------------------------------------------------------
# 1) TAXONOMY
# ---------------------------------------------------------------------------


def test_official_taxonomy_has_eight_canonical_keys():
    assert CANONICAL_CATEGORIES == OFFICIAL_8
    assert set(OFFICIAL_8).issubset(set(PRODUCT_CATEGORY_VALUES))
    assert set(OFFICIAL_8).issubset(set(ROUTINE_CATEGORIES))
    for key in OFFICIAL_8:
        assert key in GUIDANCE_CATEGORIES
    assert REQUIRED_CORE == (
        "cleansers_removers",
        "moisturizers_barrier",
        "sun_care",
    )


def test_legacy_keys_map_to_canonical():
    assert LEGACY_TO_CANONICAL["cleanser"] == "cleansers_removers"
    assert LEGACY_TO_CANONICAL["toner"] == "toners_mists"
    assert LEGACY_TO_CANONICAL["treatment"] == "serums_treatments"
    assert LEGACY_TO_CANONICAL["exfoliant"] == "exfoliators"
    assert LEGACY_TO_CANONICAL["moisturizer"] == "moisturizers_barrier"
    assert LEGACY_TO_CANONICAL["sunscreen"] == "sun_care"
    assert LEGACY_TO_CANONICAL["eye_care"] == "eye_care"
    assert LEGACY_TO_CANONICAL["mask"] == "masks_extras"
    assert to_canonical_category("lip_care") == "masks_extras"
    assert to_canonical_category("spot_patches") == "masks_extras"
    assert to_legacy_category("cleansers_removers") == "cleanser"
    assert to_legacy_category("sun_care") == "sunscreen"


def test_coerce_accepts_legacy_and_canonical():
    assert coerce_product_category("cleanser") == "cleansers_removers"
    assert coerce_product_category("cleansers_removers") == "cleansers_removers"
    assert coerce_product_category("serum") == "serums_treatments"
    assert coerce_product_category("bogus") == "unknown"


def test_keyword_map_ar_en_returns_canonical():
    assert classify_product_category("Gentle Foam Cleanser") == "cleansers_removers"
    assert classify_product_category("Daily Moisturizer Cream") == "moisturizers_barrier"
    assert classify_product_category("SPF 50 Sunscreen") == "sun_care"
    assert classify_product_category("Vitamin C Serum") == "serums_treatments"
    assert classify_product_category("AHA Exfoliant Peel") == "exfoliators"
    assert classify_product_category("Hydrating Toner") == "toners_mists"
    assert classify_product_category("Clay Mask") == "masks_extras"
    assert classify_product_category("Eye Cream Soft") == "eye_care"
    assert classify_product_category("غسول لطيف للوجه") == "cleansers_removers"
    assert classify_product_category("مرطب يومي") == "moisturizers_barrier"
    assert classify_product_category("واقي شمس SPF 30") == "sun_care"
    assert classify_product_category("سيروم فيتامين") == "serums_treatments"
    assert classify_product_category("مقشر لطيف") == "exfoliators"
    assert classify_product_category("تونر مرطب") == "toners_mists"
    assert classify_product_category("Lip Balm Care") == "masks_extras"


def test_when_for_category_uses_canonical_keys():
    assert when_for_category("sun_care", "SPF 50") == ["am"]
    assert when_for_category("exfoliators", "AHA Peel") == ["pm"]
    assert when_for_category("serums_treatments", "Retinol Serum") == ["pm"]
    assert "am" in when_for_category("cleansers_removers", "Foam Wash")


def test_backfill_maps_legacy_categories_idempotent(session):
    email = "p42a.backfill@example.com"
    # Create user directly for unit backfill (no HTTP).
    user = User(
        full_name="Backfill",
        email=email,
        hashed_password="x",
        birth_date=__import__("datetime").date(1995, 1, 1),
        city="Cairo",
        country="EG",
    )
    session.add(user)
    session.commit()
    session.refresh(user)

    legacy = _seed_scan(
        session, user.user_id, label="Old Cleanser", category="cleanser"
    )
    already = _seed_scan(
        session,
        user.user_id,
        label="New Moist",
        category="moisturizers_barrier",
    )
    unknown = _seed_scan(session, user.user_id, label="Mystery", category=None)

    n1 = backfill_scan_product_categories(session)
    session.refresh(legacy)
    session.refresh(already)
    session.refresh(unknown)
    assert legacy.product_category == "cleansers_removers"
    assert already.product_category == "moisturizers_barrier"
    assert unknown.product_category is None
    assert n1 >= 1

    n2 = backfill_scan_product_categories(session)
    session.refresh(legacy)
    assert legacy.product_category == "cleansers_removers"
    assert n2 == 0


def test_no_safe_wording_in_taxonomy_module():
    from pathlib import Path

    text = Path("lib/services/routine_taxonomy.py").read_text(encoding="utf-8")
    assert "آمن" not in text
    # Prefer "passed her scan" phrasing in product-facing helpers.
    assert "passed her scan" in Path(
        "lib/services/owned_products_eligibility.py"
    ).read_text(encoding="utf-8")
