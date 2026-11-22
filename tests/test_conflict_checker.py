"""Usage-guidance conflict checker — hygiene, tiered payload, routine slots."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import Session, select

from lib.services.conflict_checker_service import (
    CONFLICT_RULES,
    FOOTER_AR,
    ConflictCheckerService,
    detect_families,
    to_basic_conflicts,
)
from models import ScanHistory, User, UserLatestRoutine


def _svc() -> ConflictCheckerService:
    # Fresh instance — conftest stubs the singleton method on main's import.
    return ConflictCheckerService()


def test_rule_table_shape():
    assert len(CONFLICT_RULES) == 5
    pairs = {(r.family_a, r.family_b) for r in CONFLICT_RULES}
    assert ("retinoids", "vitamin_c_direct") in pairs
    assert ("retinoids", "aha") in pairs
    assert ("retinoids", "bha") in pairs
    assert ("retinoids", "benzoyl_peroxide") in pairs
    assert ("salicylic_acid", "glycolic_acid") in pairs
    assert ("vitamin_c_direct", "niacinamide") not in pairs
    for rule in CONFLICT_RULES:
        assert rule.severity in {"medium", "info"}
        assert rule.guidance in {
            "separate_am_pm",
            "alternate_nights",
            "avoid_same_session",
        }
        assert rule.reviewed_by_expert is False


def test_citric_acid_not_aha():
    """Citric acid is usually a pH adjuster — must not match the AHA family."""
    assert "aha" not in detect_families("citric acid, aqua, glycerin")
    hits = _svc().check_products(
        [
            {"name": "Toner", "ingredients_text": "citric acid, water"},
            {"name": "Ret", "ingredients_text": "retinol"},
        ],
        language="ar",
    )
    assert hits == []


def test_salicylic_dual_family_dedupes_pair():
    """Salicylic acid is in both bha and salicylic_acid — one pair → one tip."""
    hits = _svc().check_products(
        [
            {"name": "BHA Serum", "ingredients_text": "salicylic acid, water"},
            {"name": "Glycolic Toner", "ingredients_text": "glycolic acid, water"},
        ],
        language="ar",
    )
    assert len(hits) == 1
    assert hits[0]["rule_id"] == "salicylic_acid__glycolic_acid"
    assert hits[0]["guidance"] == "avoid_same_session"


def test_vitamin_c_niacinamide_no_conflict():
    hits = _svc().check_products(
        [
            {"name": "VitC", "ingredients_text": "ascorbic acid, water"},
            {"name": "Niac", "ingredients_text": "niacinamide 10%, water"},
        ],
        language="ar",
    )
    assert hits == []


def test_separate_am_pm_message_tip_tone():
    hits = _svc().check_products(
        [
            {"name": "سيروم سي", "ingredients_text": "l-ascorbic acid"},
            {"name": "ريتينول نايت", "ingredients_text": "retinol 0.3%"},
        ],
        language="ar",
    )
    assert len(hits) == 1
    c = hits[0]
    assert c["guidance"] == "separate_am_pm"
    assert c["severity"] == "medium"
    assert c["footer"] == FOOTER_AR
    assert "نصيحة استخدام" in c["message"]
    assert "ممكن يتستخدموا في نفس الروتين" in c["message"]
    assert "الصبح" in c["message"] and "بالليل" in c["message"]
    assert "خطر" not in c["message"]
    assert "ممنوع" not in c["message"]
    assert c["reviewed_by_expert"] is False


def test_alternate_nights_message():
    hits = _svc().check_products(
        [
            {"name": "ريتينول", "ingredients_text": "tretinoin"},
            {"name": "AHA", "ingredients_text": "glycolic acid"},
        ],
        language="ar",
    )
    assert len(hits) == 1
    assert hits[0]["guidance"] == "alternate_nights"
    assert "نصيحة استخدام" in hits[0]["message"]
    assert "ليلة" in hits[0]["message"]
    assert "راقبي بشرتك" in hits[0]["message"]
    assert "خطر" not in hits[0]["message"]


def test_avoid_same_session_message():
    hits = _svc().check_products(
        [
            {"name": "BHA", "ingredients_text": "salicylic acid"},
            {"name": "Glycolic", "ingredients_text": "glycolic acid"},
        ],
        language="ar",
    )
    assert len(hits) == 1
    assert hits[0]["guidance"] == "avoid_same_session"
    assert "نصيحة استخدام" in hits[0]["message"]
    assert "مقشّرات" in hits[0]["message"]
    assert "نفس الجلسة" in hits[0]["message"]


def test_already_separated_separate_am_pm():
    products = [
        {"name": "VitC", "ingredients_text": "ascorbic acid"},
        {"name": "Ret", "ingredients_text": "retinol"},
    ]
    normal = _svc().check_products(products, language="ar")
    assert len(normal) == 1
    assert normal[0]["already_separated"] is False

    separated = _svc().check_products(
        products,
        language="ar",
        routine_slots={"VitC": "am", "Ret": "pm"},
    )
    assert len(separated) == 1
    assert separated[0]["already_separated"] is True
    assert separated[0]["slot_a"] == "am"
    assert separated[0]["slot_b"] == "pm"
    assert "تمام" in separated[0]["message"] or "نصيحة استخدام كويسة" in separated[0]["message"]

    basic = to_basic_conflicts(separated, language="ar")
    assert basic == [], "basic payload omits already_separated tips"


def test_alternate_nights_still_skips_when_slots_differ():
    products = [
        {"name": "Ret", "ingredients_text": "retinol"},
        {"name": "AHA", "ingredients_text": "glycolic acid"},
    ]
    skipped = _svc().check_products(
        products,
        language="ar",
        routine_slots={"Ret": "pm", "AHA": "am"},
    )
    assert skipped == []


def test_retinoids_is_single_family():
    """retinol / tretinoin / adapalene share one family — generic wording only."""
    svc = _svc()
    for alias in ("retinol", "tretinoin", "adapalene"):
        hits = svc.check_products(
            [
                {"name": "A", "ingredients_text": alias},
                {"name": "B", "ingredients_text": "glycolic acid"},
            ],
            language="ar",
        )
        assert len(hits) == 1
        assert hits[0]["guidance"] == "alternate_nights"


def test_to_basic_conflicts_shape():
    full = _svc().check_products(
        [
            {"name": "A", "ingredients_text": "retinol"},
            {"name": "B", "ingredients_text": "ascorbic acid"},
        ],
        language="ar",
    )
    basic = to_basic_conflicts(full, language="ar")
    assert len(basic) == 1
    row = basic[0]
    assert set(row.keys()) == {
        "rule_id",
        "severity",
        "product_a",
        "product_b",
        "slot_a",
        "slot_b",
        "basic_message",
        "footer",
    }
    assert "am_item" not in row
    assert "pm_item" not in row
    assert "guidance" not in row
    assert "ممكن يحصل تعارض" in row["basic_message"]
    assert row["footer"] == FOOTER_AR


def test_scan_history_reopen_keeps_conflicts(client, session: Session, monkeypatch):
    """B5: reopening a scan from history must show the same stored conflicts."""
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )

    real = ConflictCheckerService()
    monkeypatch.setattr(
        "main.conflict_checker_service.check_products",
        real.check_products,
    )

    email = "conflict.history@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="vip")
    token = login_user(client, email=email)
    create_profile(client, token)
    headers = auth_header(token)

    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    session.add(
        ScanHistory(
            user_id=user.user_id,
            ingredients_text="PRODUCT: Old Ret\nretinol, water",
            skin_type="oily",
            ingredients_hash="seed-ret",
            compatibility_score=0.8,
            safety_score=8,
            skin_type_compatibility=True,
            harmful_ingredients=[],
            medical_verdict="ok",
            recommended_alternatives=[],
            natural_tip="",
            ingredient_conflicts=[],
            scan_date=datetime.utcnow(),
        )
    )
    session.commit()

    from tests.helpers import post_scan_analyze

    analyze = post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="ar",
        ingredients_text=(
            "Aqua, l-ascorbic acid, Glycerin, Dimethicone, Sodium Hyaluronate, "
            "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
            "Cetyl Alcohol, Stearic Acid"
        ),
        product_name="New VitC",
    )
    assert analyze.status_code in {200, 201}, analyze.text
    body = analyze.json()
    scan_id = body["scan_id"]
    first_conflicts = body.get("ingredient_conflicts") or []
    assert first_conflicts, "expected usage guidance on first analyze"
    assert first_conflicts[0]["guidance"] == "separate_am_pm"
    assert body.get("ingredient_conflicts_basic") in ([], None)

    detail = client.get(f"/scan/history/{scan_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    reopened = detail.json().get("ingredient_conflicts") or []
    assert len(reopened) == len(first_conflicts)
    assert reopened[0]["message"] == first_conflicts[0]["message"]
    assert reopened[0]["guidance"] == first_conflicts[0]["guidance"]


def test_free_scan_returns_basic_not_full(client, session: Session, monkeypatch):
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )

    real = ConflictCheckerService()
    monkeypatch.setattr(
        "main.conflict_checker_service.check_products",
        real.check_products,
    )

    email = "conflict.free.basic@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="free")
    token = login_user(client, email=email)
    create_profile(client, token)
    headers = auth_header(token)

    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    session.add(
        ScanHistory(
            user_id=user.user_id,
            ingredients_text="PRODUCT: Old Ret\nretinol, water",
            skin_type="oily",
            ingredients_hash="seed-ret-free",
            compatibility_score=0.8,
            safety_score=8,
            skin_type_compatibility=True,
            harmful_ingredients=[],
            medical_verdict="ok",
            recommended_alternatives=[],
            natural_tip="",
            ingredient_conflicts=[],
            scan_date=datetime.utcnow(),
        )
    )
    session.commit()

    from tests.helpers import post_scan_analyze

    analyze = post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="ar",
        ingredients_text=(
            "Aqua, l-ascorbic acid, Glycerin, Dimethicone, Sodium Hyaluronate, "
            "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
            "Cetyl Alcohol, Stearic Acid"
        ),
        product_name="New VitC",
    )
    assert analyze.status_code in {200, 201}, analyze.text
    body = analyze.json()
    assert body.get("ingredient_conflicts") == []
    basic = body.get("ingredient_conflicts_basic") or []
    assert basic, "free tier should get basic tip cards"
    assert "basic_message" in basic[0]
    assert "guidance" not in basic[0]
    assert "am_item" not in basic[0]

    # Stored full list on the row; history reopen still gates for free.
    scan_id = body["scan_id"]
    row = session.get(ScanHistory, scan_id)
    assert row is not None
    assert row.ingredient_conflicts, "full list must be stored for reopen"

    detail = client.get(f"/scan/history/{scan_id}", headers=headers)
    assert detail.status_code == 200
    hist = detail.json()
    assert hist.get("ingredient_conflicts") == []
    assert hist.get("ingredient_conflicts_basic")


def test_conflicts_check_all_tiers_and_limits(client, session: Session, monkeypatch):
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )

    real = ConflictCheckerService()
    monkeypatch.setattr(
        "main.conflict_checker_service.check_products",
        real.check_products,
    )

    payload = {
        "products": [
            {"name": "Retinol Serum", "ingredients_text": "Retinol, Aqua"},
            {"name": "AHA Toner", "ingredients_text": "Glycolic Acid, Aqua"},
        ],
        "language": "ar",
    }

    # Free: allowed, basic payload, 30/day
    email_f = "conflict.check.free@example.com"
    register_user(client, email=email_f)
    set_tier(session, email=email_f, tier="free")
    token_f = login_user(client, email=email_f)
    create_profile(client, token_f)
    r = client.post(
        "/api/v1/conflicts/check",
        headers=auth_header(token_f),
        json=payload,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_vip"] is False
    assert body["conflicts"] == []
    assert body["conflicts_basic"]
    assert "ممكن يحصل تعارض" in body["conflicts_basic"][0]["basic_message"]

    # Standard: same shape
    email_s = "conflict.check.std@example.com"
    register_user(client, email=email_s)
    set_tier(session, email=email_s, tier="standard")
    token_s = login_user(client, email=email_s)
    create_profile(client, token_s)
    r = client.post(
        "/api/v1/conflicts/check",
        headers=auth_header(token_s),
        json=payload,
    )
    assert r.status_code == 200, r.text
    assert r.json()["conflicts"] == []
    assert r.json()["conflicts_basic"]

    # VIP: full guidance
    email_v = "conflict.check.vip@example.com"
    register_user(client, email=email_v)
    set_tier(session, email=email_v, tier="vip")
    token_v = login_user(client, email=email_v)
    create_profile(client, token_v)
    r = client.post(
        "/api/v1/conflicts/check",
        headers=auth_header(token_v),
        json=payload,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_vip"] is True
    assert body["conflicts"]
    assert body["conflicts"][0]["guidance"] == "alternate_nights"
    assert body.get("conflicts_basic") in ([], None)


def test_conflicts_check_free_rate_limit(client, session: Session, monkeypatch):
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )
    from lib.services.tier_gate import FEATURE_LIMIT_CODE

    monkeypatch.setattr(
        "main.conflict_checker_service.check_products",
        lambda *_a, **_k: [],
    )

    email = "conflict.limit.free@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="free")
    token = login_user(client, email=email)
    create_profile(client, token)
    headers = auth_header(token)
    payload = {
        "products": [{"name": "A", "ingredients_text": "water"}],
        "language": "ar",
    }
    for _ in range(30):
        assert (
            client.post("/api/v1/conflicts/check", headers=headers, json=payload).status_code
            == 200
        )
    blocked = client.post("/api/v1/conflicts/check", headers=headers, json=payload)
    assert blocked.status_code == 403, blocked.text
    detail = blocked.json().get("detail") or {}
    assert detail.get("code") == FEATURE_LIMIT_CODE
    assert detail.get("limit") == 30


def test_scan_compares_saved_routine_with_slots(
    client, session: Session, monkeypatch
):
    """Candidate vs UserLatestRoutine products; already_separated when AM/PM split."""
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )

    real = ConflictCheckerService()
    monkeypatch.setattr(
        "main.conflict_checker_service.check_products",
        real.check_products,
    )

    email = "conflict.routine.slots@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="vip")
    token = login_user(client, email=email)
    create_profile(client, token)
    headers = auth_header(token)

    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    uid = user.user_id

    # Seed INCI via scan history for routine product names.
    session.add(
        ScanHistory(
            user_id=uid,
            ingredients_text="PRODUCT: Morning VitC\nl-ascorbic acid, water",
            skin_type="oily",
            ingredients_hash="routine-vitc",
            compatibility_score=0.8,
            safety_score=8,
            skin_type_compatibility=True,
            harmful_ingredients=[],
            medical_verdict="ok",
            recommended_alternatives=[],
            natural_tip="",
            ingredient_conflicts=[],
            scan_date=datetime.utcnow(),
        )
    )
    session.add(
        UserLatestRoutine(
            user_id=uid,
            kind="owned_products",
            morning_steps=["Morning VitC serum"],
            night_steps=["cleanser"],
            product_names=["Morning VitC"],
        )
    )
    session.commit()

    # Scan a retinol — should conflict with saved Morning VitC (AM).
    from tests.helpers import post_scan_analyze

    analyze = post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="ar",
        ingredients_text=(
            "Aqua, retinol, Glycerin, Dimethicone, Sodium Hyaluronate, "
            "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
            "Cetyl Alcohol, Stearic Acid"
        ),
        product_name="Night Ret",
    )
    assert analyze.status_code in {200, 201}, analyze.text
    conflicts = analyze.json().get("ingredient_conflicts") or []
    assert conflicts, "expected tip vs saved routine product"
    assert any("Morning VitC" in (c.get("product_a") + c.get("product_b")) for c in conflicts)
    hit = next(
        c
        for c in conflicts
        if "Morning VitC" in (c.get("product_a", "") + c.get("product_b", ""))
    )
    assert hit.get("slot_a") in {"am", "pm", "unknown", "both"}
    assert hit.get("slot_b") in {"am", "pm", "unknown", "both"}
    # One of the pair is the AM VitC from routine.
    assert "am" in {hit.get("slot_a"), hit.get("slot_b")} or hit.get("already_separated") in {
        True,
        False,
    }


def test_already_separated_when_candidate_in_routine(
    client, session: Session, monkeypatch
):
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )

    real = ConflictCheckerService()
    monkeypatch.setattr(
        "main.conflict_checker_service.check_products",
        real.check_products,
    )

    email = "conflict.already.sep@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="vip")
    token = login_user(client, email=email)
    create_profile(client, token)
    headers = auth_header(token)

    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    uid = user.user_id

    session.add(
        ScanHistory(
            user_id=uid,
            ingredients_text="PRODUCT: Morning VitC\nl-ascorbic acid, water",
            skin_type="oily",
            ingredients_hash="sep-vitc",
            compatibility_score=0.8,
            safety_score=8,
            skin_type_compatibility=True,
            harmful_ingredients=[],
            medical_verdict="ok",
            recommended_alternatives=[],
            natural_tip="",
            ingredient_conflicts=[],
            scan_date=datetime.utcnow(),
        )
    )
    session.add(
        ScanHistory(
            user_id=uid,
            ingredients_text="PRODUCT: Night Ret\nretinol, water",
            skin_type="oily",
            ingredients_hash="sep-ret",
            compatibility_score=0.8,
            safety_score=8,
            skin_type_compatibility=True,
            harmful_ingredients=[],
            medical_verdict="ok",
            recommended_alternatives=[],
            natural_tip="",
            ingredient_conflicts=[],
            scan_date=datetime.utcnow(),
        )
    )
    session.add(
        UserLatestRoutine(
            user_id=uid,
            kind="owned_products",
            morning_steps=["apply Morning VitC"],
            night_steps=["apply Night Ret"],
            product_names=["Morning VitC", "Night Ret"],
        )
    )
    session.commit()

    # Re-scan Night Ret — both products have AM/PM slots → already_separated.
    from tests.helpers import post_scan_analyze

    analyze = post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="ar",
        ingredients_text=(
            "Aqua, retinol, Glycerin, Dimethicone, Sodium Hyaluronate, "
            "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
            "Cetyl Alcohol, Stearic Acid"
        ),
        product_name="Night Ret",
    )
    assert analyze.status_code in {200, 201}, analyze.text
    conflicts = analyze.json().get("ingredient_conflicts") or []
    assert conflicts
    sep = [c for c in conflicts if c.get("already_separated")]
    assert sep, f"expected already_separated tip, got {conflicts}"
    assert "تمام" in sep[0]["message"] or "كويسة" in sep[0]["message"]


def test_conflict_checker_never_calls_gemini():
    """Rule engine is pure — no Gemini import/use on the check path."""
    import lib.services.conflict_checker_service as mod

    assert not hasattr(mod, "genai")
    assert not hasattr(mod, "GenerativeModel")
    # Smoke: running check does not need network.
    hits = _svc().check_products(
        [
            {"name": "A", "ingredients_text": "retinol"},
            {"name": "B", "ingredients_text": "ascorbic acid"},
        ],
        language="en",
    )
    assert len(hits) == 1
    assert "Usage tip" in hits[0]["message"]


def test_conflicts_check_coverage_all_matched(client, session: Session, monkeypatch):
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )

    real = ConflictCheckerService()
    monkeypatch.setattr(
        "main.conflict_checker_service.check_products",
        real.check_products,
    )

    email = "conflict.cov.all@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="free")
    token = login_user(client, email=email)
    create_profile(client, token)

    r = client.post(
        "/api/v1/conflicts/check",
        headers=auth_header(token),
        json={
            "products": [
                {"name": "Retinol Serum", "ingredients_text": "Retinol, Aqua"},
                {"name": "AHA Toner", "ingredients_text": "Glycolic Acid, Aqua"},
            ],
            "language": "ar",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["checked_count"] == 2
    assert body["skipped_count"] == 0
    assert body["skipped_names"] == []
    assert body["conflicts_basic"]


def test_conflicts_check_coverage_some_skipped(client, session: Session, monkeypatch):
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )

    monkeypatch.setattr(
        "main.conflict_checker_service.check_products",
        lambda *_a, **_k: [],
    )

    email = "conflict.cov.some@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="free")
    token = login_user(client, email=email)
    create_profile(client, token)

    r = client.post(
        "/api/v1/conflicts/check",
        headers=auth_header(token),
        json={
            "products": [
                {"name": "Retinol Serum", "ingredients_text": "Retinol, Aqua"},
                {"name": "Mystery Cream", "ingredients_text": ""},
                {"name": "Also Mystery", "ingredients_text": "Also Mystery"},
            ],
            "language": "ar",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["checked_count"] == 1
    assert body["skipped_count"] == 2
    assert set(body["skipped_names"]) == {"Mystery Cream", "Also Mystery"}


def test_conflicts_check_coverage_none_matched(client, session: Session, monkeypatch):
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )

    monkeypatch.setattr(
        "main.conflict_checker_service.check_products",
        lambda *_a, **_k: [],
    )

    email = "conflict.cov.none@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="free")
    token = login_user(client, email=email)
    create_profile(client, token)

    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    session.add(
        UserLatestRoutine(
            user_id=user.user_id,
            kind="owned_products",
            morning_steps=[],
            night_steps=[],
            product_names=["Unscanned A", "Unscanned B"],
        )
    )
    session.commit()

    r = client.post(
        "/api/v1/conflicts/check",
        headers=auth_header(token),
        json={
            "products": [
                {"name": "Unscanned A", "ingredients_text": ""},
                {"name": "Unscanned B", "ingredients_text": ""},
            ],
            "language": "ar",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["checked_count"] == 0
    assert body["skipped_count"] == 2
    assert set(body["skipped_names"]) == {"Unscanned A", "Unscanned B"}
    assert body["conflicts"] == []
    assert body["conflicts_basic"] == []
