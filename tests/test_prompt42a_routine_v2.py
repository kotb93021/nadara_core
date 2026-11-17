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


# ---------------------------------------------------------------------------
# 2) CANDIDATES + PATCH category
# ---------------------------------------------------------------------------


def test_candidates_groups_passed_scans_and_excludes(client, session):
    email = "p42a.cand@example.com"
    token = _paid(client, session, email)
    uid = _user_id(session, email)
    _seed_scan(
        session,
        uid,
        label="Gel Cleanser",
        category="cleansers_removers",
        brand="Acme",
    )
    _seed_scan(
        session,
        uid,
        label="Mystery Bottle",
        category=None,
        brand="X",
    )
    _seed_scan(
        session,
        uid,
        label="Failed Serum",
        category="serums_treatments",
        safety_score=3,
        skin_ok=False,
        harmful=[{"name": "Fragrance", "reason": "irritant"}],
    )
    r = client.get(
        "/api/v1/routine/candidates",
        headers=auth_header(token),
        params={"language": "en", "include_all_scans": "true"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert "categories" in body
    assert "unknown_category" in body
    # 55B (via include_all_scans): red products are listed (selectable), so
    # nothing is "excluded".
    assert body["excluded_count"] == 0
    cleansers = body["categories"]["cleansers_removers"]
    assert any(p["display_name"] for p in cleansers)
    assert any(p.get("brand") == "Acme" for p in cleansers)
    assert any(p.get("last_scanned") for p in cleansers)
    assert any(
        "Mystery" in (p.get("display_name") or "") for p in body["unknown_category"]
    )
    # 55B: the failed (red) product IS offered, flagged not-passed + selectable.
    offered_ids = {
        p["scan_id"]
        for cat in body["categories"].values()
        for p in cat
    } | {p["scan_id"] for p in body["unknown_category"]}
    from sqlmodel import select as _select

    failed = session.exec(
        _select(ScanHistory).where(ScanHistory.user_id == uid)
    ).all()
    failed_ids = [
        s.scan_id for s in failed if (s.product_name or "") == "Failed Serum"
    ]
    assert failed_ids
    assert failed_ids[0] in offered_ids
    failed_item = next(
        p
        for cat in list(body["categories"].values()) + [body["unknown_category"]]
        for p in cat
        if p["scan_id"] == failed_ids[0]
    )
    assert failed_item["passed"] is False
    assert failed_item["selectable"] is True
    assert failed_item["has_verdict"] is True


def test_candidates_alias_from_products_path(client, session):
    email = "p42a.cand.alias@example.com"
    token = _paid(client, session, email)
    r = client.get(
        "/routine/from-products/candidates",
        headers=auth_header(token),
        params={"language": "en"},
    )
    assert r.status_code == 200, r.text
    assert "categories" in r.json()


def test_patch_scan_category_ownership_checked(client, session):
    email = "p42a.patch.cat@example.com"
    token = _paid(client, session, email)
    uid = _user_id(session, email)
    scan = _seed_scan(session, uid, label="Blue Bottle", category=None)

    other = _paid(client, session, "p42a.patch.other@example.com")
    denied = client.patch(
        f"/scan/history/{scan.scan_id}",
        headers=auth_header(other),
        json={"product_category": "toners_mists"},
    )
    assert denied.status_code == 404

    ok = client.patch(
        f"/scan/history/{scan.scan_id}",
        headers=auth_header(token),
        json={"product_category": "toners_mists"},
    )
    assert ok.status_code == 200, ok.text
    session.refresh(scan)
    assert scan.product_category == "toners_mists"
    assert ok.json().get("category") == "toners_mists"


# ---------------------------------------------------------------------------
# 3) GOALS
# ---------------------------------------------------------------------------


def test_goals_general_without_face_scan(client, session):
    email = "p42a.goals.gen@example.com"
    token = _paid(client, session, email)
    r = client.get("/api/v1/routine/goals", headers=auth_header(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "general"
    codes = [g["code"] for g in body["goals"]]
    assert codes == [
        "pigmentation",
        "acne",
        "radiance",
        "hydration",
        "oil_control",
    ]
    assert body["max_select"] == 3


def test_goals_from_fresh_face_scan(client, session):
    email = "p42a.goals.face@example.com"
    token = _paid(client, session, email)
    uid = _user_id(session, email)
    session.add(
        FaceScan(
            user_id=uid,
            acne_score=3,
            pigmentation_score=8,
            radiance_score=4,
            overall_score=5,
            summary="Visible dullness and oiliness around pores",
            advice="",
            concerns=["acne", "dullness"],
            scan_date=datetime.utcnow(),
        )
    )
    session.commit()
    r = client.get("/api/v1/routine/goals", headers=auth_header(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "face_scan"
    codes = [g["code"] for g in body["goals"]]
    assert "acne" in codes
    assert "radiance" in codes
    assert body["max_select"] == 3


def test_goals_stale_face_scan_falls_back_to_general(client, session):
    email = "p42a.goals.stale@example.com"
    token = _paid(client, session, email)
    uid = _user_id(session, email)
    session.add(
        FaceScan(
            user_id=uid,
            acne_score=2,
            pigmentation_score=2,
            radiance_score=2,
            overall_score=2,
            summary="acne",
            advice="",
            concerns=["acne"],
            scan_date=datetime.utcnow() - timedelta(days=45),
        )
    )
    session.commit()
    r = client.get("/api/v1/routine/goals", headers=auth_header(token))
    assert r.status_code == 200, r.text
    assert r.json()["source"] == "general"


# ---------------------------------------------------------------------------
# 4) GENERATE by ids + personalization sources + old-client names
# ---------------------------------------------------------------------------


def test_generate_by_product_ids(client, session):
    email = "p42a.gen.ids@example.com"
    token = _paid(client, session, email)
    uid = _user_id(session, email)
    a = _seed_scan(
        session, uid, label="Foam Cleanser", category="cleansers_removers"
    )
    b = _seed_scan(
        session, uid, label="Day Cream", category="moisturizers_barrier"
    )
    c = _seed_scan(
        session, uid, label="Daily SPF", category="sun_care"
    )
    session.add(
        FaceScan(
            user_id=uid,
            acne_score=4,
            pigmentation_score=7,
            radiance_score=6,
            overall_score=6,
            summary="Mild congestion on cheeks",
            advice="",
            concerns=["acne"],
            scan_date=datetime.utcnow(),
        )
    )
    session.commit()
    r = client.post(
        "/routine/from-products",
        headers=auth_header(token),
        json={
            "product_ids": [a.scan_id, b.scan_id, c.scan_id],
            "goals": ["acne", "hydration", "radiance", "oil_control"],
            "language": "en",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert {g["key"] for g in body["categories"]} <= set(OFFICIAL_8) | {"unknown"}
    assert "cleansers_removers" in {g["key"] for g in body["categories"]}
    notes = body.get("goal_notes") or []
    assert len(notes) == 3  # max 3
    assert {n["goal"] for n in notes} <= {"acne", "hydration", "radiance", "oil_control"}
    sources = body.get("personalized_from") or []
    assert "scan_history" in sources
    assert "skin_type" in sources
    assert "face_scan" in sources
    # Old-client legacy categories still present.
    assert body.get("legacy_categories")
    assert any(g["key"] == "cleanser" for g in body["legacy_categories"])


def test_generate_legacy_product_names_still_works(client, session):
    email = "p42a.gen.legacy@example.com"
    token = _paid(client, session, email)
    uid = _user_id(session, email)
    _seed_scan(session, uid, label="Soft Moist", category="moisturizers_barrier")
    r = client.post(
        "/routine/from-products",
        headers=auth_header(token),
        json={"product_names": ["Soft Moist"], "language": "en"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert "personalized_from" in body
    assert "scan_history" in body["personalized_from"]


# ---------------------------------------------------------------------------
# 5) Chat grounding includes products, goals, result summary
# ---------------------------------------------------------------------------


def test_chat_grounding_includes_latest_owned_routine(client, session):
    from lib.services.chat_context import ChatContextPayload, build_chat_context_block
    from models import UserLatestRoutine
    from sqlmodel import select as _select

    email = "p42a.chat@example.com"
    token = _paid(client, session, email)
    uid = _user_id(session, email)
    a = _seed_scan(
        session, uid, label="Foam Cleanser", category="cleansers_removers"
    )
    r = client.post(
        "/routine/from-products",
        headers=auth_header(token),
        json={
            "product_ids": [a.scan_id],
            "goals": ["acne", "hydration"],
            "language": "en",
        },
    )
    assert r.status_code == 200, r.text

    row = session.exec(
        _select(UserLatestRoutine).where(UserLatestRoutine.user_id == uid)
    ).first()
    assert row is not None
    assert "acne" in (row.goals or [])
    assert (row.result_summary or "").strip()

    user = session.exec(_select(User).where(User.email == email)).first()
    block = build_chat_context_block(
        session,
        user,
        context=ChatContextPayload(type="owned_routine"),
        client_context={},
        language="en",
    )
    assert "selected_products:" in block or "saved_routine_products:" in block
    assert "acne" in block
    assert "goals" in block.casefold() or "saved_routine_goals" in block
    assert "result_summary" in block or "saved_routine_summary" in block
