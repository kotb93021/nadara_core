"""PROMPT 27A — owned-products routine eligibility, categories, missing."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import select

from lib.services.ingredient_guidance import guidance_contains_banned_brand
from lib.services.owned_products_eligibility import (
    CHAT_PREFILL_KEY,
    SAFE_MIN_SAFETY_SCORE,
    allergy_or_sensitivity_hit,
    classify_product_category,
    partition_owned_products,
    scan_is_concerning,
    when_for_category,
)
from models import ScanHistory, SkinProfile, User, UserLatestRoutine
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
)


def _paid(client, session, email: str) -> str:
    register_user(client, email=email)
    set_tier(session, email=email, tier="standard")
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


def _seed_scan(
    session,
    user_id: int,
    *,
    label: str,
    safety_score: int = 8,
    skin_ok: bool = True,
    harmful: list | None = None,
    ingredients_extra: str = "Aqua, Glycerin",
) -> ScanHistory:
    row = ScanHistory(
        user_id=user_id,
        ingredients_text=f"PRODUCT: {label}\n{ingredients_extra}",
        skin_type="oily",
        ingredients_hash=f"hash-{label}-{safety_score}",
        compatibility_score=safety_score / 10.0,
        safety_score=safety_score,
        skin_type_compatibility=skin_ok,
        harmful_ingredients=harmful or [],
        medical_verdict="",
        recommended_alternatives=[],
        natural_tip="",
        scan_date=datetime.utcnow(),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


# ---------------------------------------------------------------------------
# Unit: eligibility mirrors mobile isSafe
# ---------------------------------------------------------------------------


def test_safe_min_score_matches_mobile_is_safe():
    assert SAFE_MIN_SAFETY_SCORE == 7


def test_scan_concerning_low_score():
    class _S:
        safety_score = 6
        skin_type_compatibility = True
        harmful_ingredients = []

    assert scan_is_concerning(_S()) is True


def test_scan_concerning_skin_mismatch():
    class _S:
        safety_score = 9
        skin_type_compatibility = False
        harmful_ingredients = []

    assert scan_is_concerning(_S()) is True


def test_scan_concerning_flags():
    class _S:
        safety_score = 9
        skin_type_compatibility = True
        harmful_ingredients = [{"name": "Fragrance", "reason": "irritant"}]

    assert scan_is_concerning(_S()) is True


def test_scan_eligible_clean():
    class _S:
        safety_score = 7
        skin_type_compatibility = True
        harmful_ingredients = []

    assert scan_is_concerning(_S()) is False


def test_allergy_hit_on_ingredients():
    assert allergy_or_sensitivity_hit(
        "Aqua, Niacinamide, Glycerin", allergies=["niacinamide"]
    )
    assert not allergy_or_sensitivity_hit(
        "Aqua, Glycerin", allergies=["niacinamide"]
    )


# ---------------------------------------------------------------------------
# Unit: category mapping ar + en + ambiguous
# ---------------------------------------------------------------------------


def test_category_mapping_english_names():
    assert classify_product_category("Gentle Foam Cleanser") == "cleansers_removers"
    assert classify_product_category("Daily Moisturizer Cream") == "moisturizers_barrier"
    assert classify_product_category("SPF 50 Sunscreen") == "sun_care"
    assert classify_product_category("Vitamin C Serum") == "serums_treatments"
    assert classify_product_category("AHA Exfoliant Peel") == "exfoliators"
    assert classify_product_category("Hydrating Toner") == "toners_mists"
    assert classify_product_category("Clay Mask") == "masks_extras"
    assert classify_product_category("Eye Cream Soft") == "eye_care"


def test_category_mapping_arabic_names():
    assert classify_product_category("غسول لطيف للوجه") == "cleansers_removers"
    assert classify_product_category("مرطب يومي") == "moisturizers_barrier"
    assert classify_product_category("واقي شمس SPF 30") == "sun_care"
    assert classify_product_category("سيروم فيتامين") == "serums_treatments"
    assert classify_product_category("مقشر لطيف") == "exfoliators"


def test_category_ambiguous_becomes_unknown():
    assert classify_product_category("Blue Bottle Night") == "unknown"
    assert classify_product_category("منتج العناية الخاص") == "unknown"


def test_stored_category_wins():
    assert (
        classify_product_category("Blue Bottle", stored_category="sun_care")
        == "sun_care"
    )


def test_sunscreen_am_only_exfoliant_pm_only():
    assert when_for_category("sun_care", "SPF 50") == ["am"]
    assert when_for_category("exfoliators", "AHA Peel") == ["pm"]
    assert when_for_category("serums_treatments", "Retinol Serum") == ["pm"]
    assert "am" in when_for_category("cleansers_removers", "Foam Wash")
    assert "pm" in when_for_category("cleansers_removers", "Foam Wash")


# ---------------------------------------------------------------------------
# Unit: partition + missing uncertain rule
# ---------------------------------------------------------------------------


def test_partition_unscanned_and_excluded():
    class _Good:
        scan_id = 1
        safety_score = 8
        skin_type_compatibility = True
        harmful_ingredients = []
        ingredients_text = "PRODUCT: Good Cleanser\nAqua"

    class _Bad:
        # 55B: a no-verdict scan (identity-only pattern) is excluded; a red
        # scan with flags would now stay eligible.
        scan_id = 2
        safety_score = 0
        skin_type_compatibility = False
        harmful_ingredients = []
        ingredients_text = "PRODUCT: Bad Serum\nINGREDIENTS:"

    def match(name: str):
        if "Good" in name:
            return _Good()
        if "Bad" in name:
            return _Bad()
        return None

    out = partition_owned_products(
        ["Good Cleanser", "Bad Serum", "Mystery Thing"],
        match_scan=match,
    )
    assert out["unscanned_count"] == 1
    assert out["excluded_count"] == 1
    assert out["excluded_ids"] == [2]
    assert out["eligible_names"] == ["Good Cleanser"]


def test_missing_uncertain_when_unknown_present():
    from lib.services.owned_products_eligibility import build_missing_entries

    missing = build_missing_entries(
        {"cleansers_removers"},
        unknown_count=1,
        language="en",
        skin_type="oily",
    )
    by_key = {m["key"]: m for m in missing}
    assert "moisturizers_barrier" in by_key
    assert by_key["moisturizers_barrier"]["uncertain"] is True
    assert "sun_care" in by_key
    assert by_key["sun_care"]["uncertain"] is True
    assert guidance_contains_banned_brand(by_key["sun_care"]["guidance"]) == []


def test_missing_certain_when_no_unknown():
    from lib.services.owned_products_eligibility import build_missing_entries

    missing = build_missing_entries(
        {"cleansers_removers", "moisturizers_barrier"},
        unknown_count=0,
        language="en",
        skin_type="dry",
    )
    assert len(missing) == 1
    assert missing[0]["key"] == "sun_care"
    assert missing[0]["uncertain"] is False
    assert missing[0]["required"] is True


# ---------------------------------------------------------------------------
# API integration
# ---------------------------------------------------------------------------


def test_from_products_keeps_red_excludes_no_verdict_and_adds_fields(client, session):
    token = _paid(client, session, "own.excl@example.com")
    user = session.exec(
        select(User).where(User.email == "own.excl@example.com")
    ).first()
    assert user is not None
    good = _seed_scan(
        session, user.user_id, label="Good Cleanser Foam", safety_score=8
    )
    bad = _seed_scan(
        session,
        user.user_id,
        label="Risky Night Cream",
        safety_score=4,
        skin_ok=False,
        harmful=[{"name": "Fragrance", "reason": "irritant"}],
        ingredients_extra="Aqua, Fragrance, Parfum",
    )
    # 55B: no-verdict scan (score 0, no flags, no skin match) stays excluded.
    blank = _seed_scan(
        session,
        user.user_id,
        label="Blank Jar",
        safety_score=0,
        skin_ok=False,
        ingredients_extra="INGREDIENTS:",
    )
    _ = good
    response = client.post(
        "/routine/from-products",
        headers=auth_header(token),
        json={
            "products": [
                "Good Cleanser Foam",
                "Risky Night Cream",
                "Blank Jar",
                "Never Scanned Oil",
            ],
            "language": "en",
            "include_all_scans": True,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    # Legacy fields still present.
    assert "morning_steps" in body
    assert "night_steps" in body
    assert "expert_advice" in body
    assert "missing_essential_steps" in body
    assert "ingredient_conflicts" in body
    assert "ingredient_conflicts_basic" in body
    assert "cycle_phase" in body
    assert "skin_type" in body
    assert "skin_concern" in body

    assert body["excluded_count"] == 1
    assert blank.scan_id in body["excluded_ids"]
    assert bad.scan_id not in body["excluded_ids"]
    assert body["unscanned_count"] == 1
    assert body["chat_prefill_key"] == CHAT_PREFILL_KEY

    eligible_names = [
        p["name"]
        for cat in body["categories"]
        for p in cat["products"]
    ]
    assert "Good Cleanser Foam" in eligible_names
    assert "Risky Night Cream" in eligible_names  # red is routine-eligible (55B)
    assert "Blank Jar" not in eligible_names
    assert "Never Scanned Oil" not in eligible_names

    # Saved routine only eligible names.
    row = session.exec(
        select(UserLatestRoutine).where(UserLatestRoutine.user_id == user.user_id)
    ).first()
    assert row is not None
    names = list(row.product_names or [])
    assert "Good Cleanser Foam" in names
    assert "Risky Night Cream" in names
    assert "Blank Jar" not in names
    assert "Never Scanned Oil" not in names


def test_from_products_allergy_excludes(client, session):
    token = _paid(client, session, "own.allergy@example.com")
    user = session.exec(
        select(User).where(User.email == "own.allergy@example.com")
    ).first()
    assert user is not None
    scan = _seed_scan(
        session,
        user.user_id,
        label="Niacinamide Gel",
        safety_score=9,
        skin_ok=True,
        harmful=[],
        ingredients_extra="Aqua, Niacinamide, Glycerin",
    )
    response = client.post(
        "/routine/from-products",
        headers=auth_header(token),
        json={
            "products": ["Niacinamide Gel"],
            "language": "en",
            "allergies": ["Niacinamide"],
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["excluded_count"] == 1
    assert scan.scan_id in body["excluded_ids"]
    assert body["categories"] == [] or all(
        p["name"] != "Niacinamide Gel"
        for cat in body["categories"]
        for p in cat["products"]
    )


def test_from_products_empty_eligible_no_crash(client, session):
    token = _paid(client, session, "own.empty@example.com")
    user = session.exec(
        select(User).where(User.email == "own.empty@example.com")
    ).first()
    assert user is not None
    _seed_scan(
        session,
        user.user_id,
        label="Bad Only",
        # 55B: red scans are eligible, so use a no-verdict scan to keep the
        # "nothing eligible" path covered.
        safety_score=0,
        skin_ok=False,
        ingredients_extra="INGREDIENTS:",
    )
    response = client.post(
        "/routine/from-products",
        headers=auth_header(token),
        json={"products": ["Bad Only", "Ghost Product"], "language": "ar"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["excluded_count"] >= 1
    assert body["unscanned_count"] >= 1
    assert isinstance(body["morning_steps"], list)
    assert isinstance(body["night_steps"], list)
    missing_keys = {m["key"] for m in body["missing"]}
    assert {"cleansers_removers", "moisturizers_barrier", "sun_care"} <= missing_keys
    for m in body["missing"]:
        assert m["required"] is True
        assert "guidance" in m
        assert guidance_contains_banned_brand(m["guidance"]) == []


def test_from_products_sunscreen_when_am_only(client, session):
    token = _paid(client, session, "own.spf@example.com")
    user = session.exec(
        select(User).where(User.email == "own.spf@example.com")
    ).first()
    assert user is not None
    _seed_scan(
        session, user.user_id, label="Daily SPF 50 Sunscreen", safety_score=8
    )
    _seed_scan(session, user.user_id, label="Cream Cleanser", safety_score=8)
    _seed_scan(session, user.user_id, label="Soft Moisturizer", safety_score=8)
    response = client.post(
        "/routine/from-products",
        headers=auth_header(token),
        json={
            "products": [
                "Daily SPF 50 Sunscreen",
                "Cream Cleanser",
                "Soft Moisturizer",
            ],
            "language": "en",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    spf = next(
        p
        for cat in body["categories"]
        if cat["key"] == "sun_care"
        for p in cat["products"]
    )
    assert spf["when"] == ["am"]
    # Core present → no certain missing for those three.
    missing_certain = [
        m for m in body["missing"] if not m["uncertain"] and m["key"] in {
            "cleansers_removers", "moisturizers_barrier", "sun_care"
        }
    ]
    assert missing_certain == []


def test_from_products_unknown_makes_missing_uncertain(client, session):
    token = _paid(client, session, "own.unk@example.com")
    user = session.exec(
        select(User).where(User.email == "own.unk@example.com")
    ).first()
    assert user is not None
    _seed_scan(session, user.user_id, label="Cream Cleanser", safety_score=8)
    _seed_scan(session, user.user_id, label="Mystery Blue Bottle", safety_score=8)
    response = client.post(
        "/routine/from-products",
        headers=auth_header(token),
        json={
            "products": ["Cream Cleanser", "Mystery Blue Bottle"],
            "language": "en",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    by_key = {m["key"]: m for m in body["missing"]}
    assert by_key["sun_care"]["uncertain"] is True
    assert by_key["moisturizers_barrier"]["uncertain"] is True


def test_conflicts_only_on_eligible(client, session, monkeypatch):
    token = _paid(client, session, "own.conf@example.com")
    user = session.exec(
        select(User).where(User.email == "own.conf@example.com")
    ).first()
    assert user is not None
    _seed_scan(
        session,
        user.user_id,
        label="Good Cleanser",
        safety_score=8,
        ingredients_extra="Aqua, Glycerin",
    )
    _seed_scan(
        session,
        user.user_id,
        label="Bad Retinol",
        safety_score=3,
        skin_ok=False,
        harmful=[{"name": "Retinol", "reason": "irritant"}],
        ingredients_extra="Retinol, Fragrance",
    )

    seen_names: list[str] = []

    def _spy(products, **_kwargs):
        seen_names.extend([p.get("name") for p in products])
        return []

    monkeypatch.setattr(
        "main.conflict_checker_service.check_products", _spy
    )

    response = client.post(
        "/routine/from-products",
        headers=auth_header(token),
        json={
            "products": ["Good Cleanser", "Bad Retinol"],
            "language": "en",
            # 55B: red alone no longer excludes; her declared allergy does.
            "allergies": ["Retinol"],
        },
    )
    assert response.status_code == 200, response.text
    assert "Good Cleanser" in seen_names
    assert "Bad Retinol" not in seen_names
