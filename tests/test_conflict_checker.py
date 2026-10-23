"""Usage-guidance conflict checker — rules, messages, schedule, history reopen."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlmodel import Session, select

from lib.services.conflict_checker_service import (
    CONFLICT_RULES,
    FOOTER_AR,
    ConflictCheckerService,
)
from models import ScanHistory, User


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


def test_vitamin_c_niacinamide_no_conflict():
    hits = _svc().check_products(
        [
            {"name": "VitC", "ingredients_text": "ascorbic acid, water"},
            {"name": "Niac", "ingredients_text": "niacinamide 10%, water"},
        ],
        language="ar",
    )
    assert hits == []


def test_separate_am_pm_message():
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
    assert "ممكن يتستخدموا في نفس الروتين" in c["message"]
    assert "الصبح" in c["message"] and "بالليل" in c["message"]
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
    assert "ليلة" in hits[0]["message"]
    assert "راقبي بشرتك" in hits[0]["message"]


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
    assert "مقشّرات" in hits[0]["message"]
    assert "نفس الجلسة" in hits[0]["message"]


def test_schedule_awareness_skips_when_slots_differ():
    products = [
        {"name": "VitC", "ingredients_text": "ascorbic acid"},
        {"name": "Ret", "ingredients_text": "retinol"},
    ]
    normal = _svc().check_products(products, language="ar")
    assert len(normal) == 1
    skipped = _svc().check_products(
        products,
        language="ar",
        routine_slots={"VitC": "am", "Ret": "pm"},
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


def test_scan_history_reopen_keeps_conflicts(client, session: Session, monkeypatch):
    """B5: reopening a scan from history must show the same stored conflicts."""
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )

    # Use a real checker instance (conftest stubs the singleton to []).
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

    # Seed a prior scan that will conflict with the new one (retinoid history).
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

    analyze = client.post(
        "/scan/analyze",
        headers=headers,
        data={
            "ingredients_text": "PRODUCT: New VitC\nl-ascorbic acid, water",
            "language": "ar",
        },
    )
    assert analyze.status_code in {200, 201}, analyze.text
    body = analyze.json()
    scan_id = body["scan_id"]
    first_conflicts = body.get("ingredient_conflicts") or []
    assert first_conflicts, "expected usage guidance on first analyze"
    assert first_conflicts[0]["guidance"] == "separate_am_pm"

    detail = client.get(f"/scan/history/{scan_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    reopened = detail.json().get("ingredient_conflicts") or []
    assert len(reopened) == len(first_conflicts)
    assert reopened[0]["message"] == first_conflicts[0]["message"]
    assert reopened[0]["guidance"] == first_conflicts[0]["guidance"]
