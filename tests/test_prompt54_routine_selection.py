"""PROMPT 54 Step 3 + addendum — routine-from-products respects her selection.

* step count follows the selection (no fixed 3) — prompt + schema + output guard
* the model never adds a product she did not select (1 / 3 / 8 products)
* goals never leak raw codes into Arabic text
* a stored identity_only row (score 0, no flags) is listed but never
  selectable and never enters the routine (55B: no-verdict rule, mobile
  ``noVerdict``)
"""

from __future__ import annotations

import re
from datetime import datetime
from types import SimpleNamespace

import pytest

import ai_service
from lib.services.owned_products_eligibility import scan_is_concerning
from models import ScanHistory
from tests.test_prompt42a_routine_v2 import _paid, _seed_scan, _user_id

PRODUCTS_8 = [
    "Foam Cleanser",
    "Rose Toner",
    "Niacinamide Serum",
    "BHA Exfoliant",
    "Barrier Cream",
    "Daily SPF 50",
    "Eye Gel",
    "Clay Mask",
]
SLOTS_8 = {
    "Foam Cleanser": ["am", "pm"],
    "Rose Toner": ["am", "pm"],
    "Niacinamide Serum": ["am", "pm"],
    "BHA Exfoliant": ["pm"],
    "Barrier Cream": ["am", "pm"],
    "Daily SPF 50": ["am"],
    "Eye Gel": ["pm"],
    "Clay Mask": ["pm"],
}


def _run(monkeypatch, products, *, morning, night, slots=None):
    captured: list[str] = []

    def fake_generate(*, operation, model, contents, config=None):
        captured.append(str(contents))
        return SimpleNamespace(
            parsed=ai_service.SkinRoutineFromProductsResult(
                morning_steps=morning,
                night_steps=night,
                expert_advice="x",
                missing_essential_steps=[],
            ),
            text="",
        )

    monkeypatch.setattr(ai_service, "_generate_content_logged", fake_generate)
    out = ai_service.generate_routine_from_owned_products(
        "oily", products, language="en", product_slots=slots
    )
    return captured[0], out


def test_schema_descriptions_do_not_fix_three_steps():
    fields = ai_service.SkinRoutineFromProductsResult.model_fields
    for name in ("morning_steps", "night_steps"):
        desc = fields[name].description or ""
        assert not re.search(r"exactly\s*3|three", desc, re.IGNORECASE), desc
        assert "selected product" in desc


@pytest.mark.parametrize("n", [1, 3, 8])
def test_prompt_lists_only_selection_and_no_fixed_count(monkeypatch, n):
    products = PRODUCTS_8[:n]
    prompt, _ = _run(
        monkeypatch,
        products,
        morning=[f"{p} — use" for p in products],
        night=[f"{p} — use" for p in products],
        slots={p: SLOTS_8[p] for p in products},
    )
    assert not re.search(r"exactly\s*3", prompt, re.IGNORECASE)
    assert f"Her selected products ({n})" in prompt
    for p in products:
        assert f"- {p} (" in prompt
    for p in PRODUCTS_8[n:]:
        assert p not in prompt
    assert re.search(r"NEVER add, mention or invent any other product", prompt)


def test_one_product_invented_steps_are_dropped(monkeypatch):
    _, out = _run(
        monkeypatch,
        ["Foam Cleanser"],
        morning=["Foam Cleanser — gentle wash", "Any SPF 50 sunscreen"],
        night=["Foam Cleanser — evening wash", "A rich night cream"],
        slots={"Foam Cleanser": ["am", "pm"]},
    )
    assert out["morning_steps"] == ["Foam Cleanser — gentle wash"]
    assert out["night_steps"] == ["Foam Cleanser — evening wash"]


def test_three_products_keep_three_steps_not_padded(monkeypatch):
    products = PRODUCTS_8[:3]
    _, out = _run(
        monkeypatch,
        products,
        morning=[f"{p} — am" for p in products] + ["Vitamin C serum (buy one)"],
        night=[f"{p} — pm" for p in products],
        slots={p: SLOTS_8[p] for p in products},
    )
    assert len(out["morning_steps"]) == 3
    assert len(out["night_steps"]) == 3


def test_eight_products_are_not_capped_at_three(monkeypatch):
    morning = [f"{p} — am" for p in PRODUCTS_8 if "am" in SLOTS_8[p]]
    night = [f"{p} — pm" for p in PRODUCTS_8 if "pm" in SLOTS_8[p]]
    _, out = _run(monkeypatch, PRODUCTS_8, morning=morning, night=night, slots=SLOTS_8)
    assert out["morning_steps"] == morning  # 5 steps
    assert out["night_steps"] == night  # 7 steps
    assert len(out["morning_steps"]) == 5 and len(out["night_steps"]) == 7


def test_model_ignoring_names_falls_back_to_selection(monkeypatch):
    _, out = _run(
        monkeypatch,
        ["Barrier Cream", "Daily SPF 50"],
        morning=["moisturize", "sunscreen"],
        night=["moisturize"],
        slots={"Barrier Cream": ["am", "pm"], "Daily SPF 50": ["am"]},
    )
    assert out["morning_steps"] == ["Barrier Cream", "Daily SPF 50"]
    assert out["night_steps"] == ["Barrier Cream"]


def test_from_products_arabic_has_no_raw_goal_codes_or_english_summary(
    client, session, monkeypatch
):
    email = "p54.goals.ar@example.com"
    token = _paid(client, session, email)
    uid = _user_id(session, email)
    a = _seed_scan(session, uid, label="Foam Cleanser", category="cleansers_removers")
    from models import FaceScan

    session.add(
        FaceScan(
            user_id=uid,
            acne_score=5,
            pigmentation_score=6,
            radiance_score=5,
            overall_score=6,
            summary="Restoring natural hydration and brightening dullness",
            advice="",
            concerns=["dryness"],
            scan_date=datetime.utcnow(),
        )
    )
    session.commit()
    r = client.post(
        "/routine/from-products",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "product_ids": [a.scan_id],
            "goals": ["hydration", "barrier", "clearer_look"],
            "language": "ar",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    advice = body["expert_advice"]
    assert "Restoring natural hydration" not in advice
    for code in ("hydration", "barrier", "clearer_look", "acne"):
        assert code not in advice
    for note in body["goal_notes"]:
        assert not re.search(r"[A-Za-z]{3,}", note["note"]), note
    assert {n["goal"] for n in body["goal_notes"]} == {"hydration", "acne"}


def _identity_only_row(session, uid: int) -> ScanHistory:
    row = ScanHistory(
        user_id=uid,
        ingredients_text="PRODUCT: Mystery Jar\nBRAND: Acme\nINGREDIENTS:",
        skin_type="oily",
        ingredients_hash="p54-identity-only",
        compatibility_score=0.0,
        safety_score=0,
        skin_type_compatibility=False,
        harmful_ingredients=[],
        medical_verdict="",
        recommended_alternatives=[],
        natural_tip="",
        product_category="moisturizers_barrier",
        product_brand="Acme",
        product_name="Mystery Jar",
        scan_date=datetime.utcnow(),
    )
    if hasattr(row, "analysis_source"):
        row.analysis_source = "identity_only"
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def test_identity_only_row_is_concerning_by_shared_rule(session):
    row = SimpleNamespace(safety_score=0, skin_type_compatibility=False, harmful_ingredients=[])
    assert scan_is_concerning(row)
    row_true_skin = SimpleNamespace(
        safety_score=0, skin_type_compatibility=True, harmful_ingredients=[]
    )
    assert scan_is_concerning(row_true_skin)


def test_identity_only_row_never_selectable_nor_in_routine(client, session):
    email = "p54.identity@example.com"
    token = _paid(client, session, email)
    uid = _user_id(session, email)
    good = _seed_scan(session, uid, label="Foam Cleanser", category="cleansers_removers")
    ident = _identity_only_row(session, uid)

    r = client.get(
        "/api/v1/routine/candidates",
        headers={"Authorization": f"Bearer {token}"},
        params={"language": "ar", "include_all_scans": "true"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [
        p["scan_id"]
        for rows in body["categories"].values()
        for p in rows
    ] + [p["scan_id"] for p in body["unknown_category"]]
    assert good.scan_id in ids
    # 55B (via include_all_scans): no-verdict products are still listed, but
    # never selectable.
    assert ident.scan_id in ids
    listed = {
        p["scan_id"]: p
        for rows in body["categories"].values()
        for p in rows
    } | {p["scan_id"]: p for p in body["unknown_category"]}
    assert listed[ident.scan_id]["selectable"] is False
    assert listed[ident.scan_id]["has_verdict"] is False
    assert listed[good.scan_id]["selectable"] is True
    assert body["excluded_count"] == 0

    r = client.post(
        "/routine/from-products",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "product_ids": [good.scan_id, ident.scan_id],
            "language": "ar",
            "include_all_scans": True,
        },
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert ident.scan_id in out["excluded_ids"]
    assert out["excluded_count"] == 1
    names = [p["name"] for g in out["categories"] for p in g["products"]]
    assert all("Mystery" not in n for n in names)
