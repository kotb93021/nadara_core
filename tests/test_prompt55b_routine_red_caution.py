"""PROMPT 55B Part D — red products are routine-eligible and carry a caution."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import pytest

import ai_service
from lib.services.owned_products_eligibility import (
    partition_owned_products,
    scan_has_no_verdict,
    scan_is_concerning,
)
from lib.services.routine_candidates import build_routine_candidates
from lib.services.routine_from_products_v2 import partition_owned_products_by_ids
from models import ScanHistory
from tests.helpers import auth_header
from tests.test_prompt42a_routine_v2 import _paid, _seed_scan, _user_id

CAUTION_EN = (
    "This product has an ingredient of concern — patch-test it first and "
    "watch your skin."
)
CAUTION_AR = "المنتج ده فيه مادة مقلقة — جرّبيه على جزء صغير الأول وراقبي بشرتك."

RED_FLAGS = [{"name": "Alcohol Denat", "reason": "drying"}]


class _Scan:
    def __init__(
        self,
        scan_id,
        *,
        score=8,
        skin_ok=True,
        harmful=None,
        ingredients="PRODUCT: X\nAqua, Glycerin",
        analysis_source=None,
        category=None,
    ):
        self.scan_id = scan_id
        self.safety_score = score
        self.skin_type_compatibility = skin_ok
        self.harmful_ingredients = harmful or []
        self.ingredients_text = ingredients
        self.analysis_source = analysis_source
        self.product_category = category
        self.product_brand = None
        self.product_name = None
        self.custom_display_name = None


# --- eligibility -----------------------------------------------------------------


def test_scan_has_no_verdict_rules():
    assert scan_has_no_verdict(None)
    assert scan_has_no_verdict(_Scan(1, score=0, skin_ok=False))
    assert scan_has_no_verdict(_Scan(1, analysis_source="identity_only", score=9))
    assert scan_has_no_verdict(
        _Scan(1, score=0, skin_ok=True, ingredients="PRODUCT: X\nINGREDIENTS:")
    )
    # Red with flags is NOT no-verdict, nor is a plain low score.
    assert not scan_has_no_verdict(_Scan(1, score=3, skin_ok=False, harmful=RED_FLAGS))
    assert not scan_has_no_verdict(_Scan(1, score=4, skin_ok=False))
    assert not scan_has_no_verdict(_Scan(1, score=8))


def test_scan_is_concerning_is_unchanged():
    assert scan_is_concerning(_Scan(1, score=3, skin_ok=False, harmful=RED_FLAGS))
    assert scan_is_concerning(_Scan(1, score=6))
    assert not scan_is_concerning(_Scan(1, score=7))


def test_partition_by_ids_keeps_red_excludes_no_verdict_and_allergy():
    scans = {
        1: _Scan(1, ingredients="PRODUCT: Green Cleanser\nAqua"),
        2: _Scan(
            2,
            score=3,
            skin_ok=False,
            harmful=RED_FLAGS,
            ingredients="PRODUCT: Red Serum\nAqua, Alcohol Denat",
        ),
        3: _Scan(
            3,
            score=0,
            skin_ok=False,
            ingredients="PRODUCT: Mystery Jar\nINGREDIENTS:",
            analysis_source="identity_only",
        ),
        4: _Scan(
            4, ingredients="PRODUCT: Nia Gel\nAqua, Niacinamide"
        ),
    }
    out = partition_owned_products_by_ids(
        [1, 2, 3, 4],
        scans_by_id=scans,
        allergies=["niacinamide"],
        include_all_scans=True,
    )
    eligible_ids = {e["id"] for e in out["eligible"]}
    assert eligible_ids == {1, 2}
    by_id = {e["id"]: e for e in out["eligible"]}
    assert by_id[1]["passed"] is True and by_id[2]["passed"] is False
    assert by_id[2]["flags"] == ["Alcohol Denat"]
    assert set(out["excluded_ids"]) == {3, 4}
    reasons = {p["id"]: p["reason"] for p in out["excluded_products"]}
    assert reasons == {3: "no_verdict", 4: "allergy"}


def test_partition_by_names_keeps_red():
    red = _Scan(
        2,
        score=3,
        skin_ok=False,
        harmful=RED_FLAGS,
        ingredients="PRODUCT: Red Serum\nAqua, Alcohol Denat",
    )
    out = partition_owned_products(
        ["Red Serum"], match_scan=lambda _n: red, include_all_scans=True
    )
    assert out["eligible_names"] == ["Red Serum"]
    assert out["excluded_count"] == 0
    assert out["eligible"][0]["passed"] is False


# --- candidates --------------------------------------------------------------------


def test_candidates_list_red_and_flag_no_verdict(client, session):
    email = "p55b.cand@example.com"
    _paid(client, session, email)
    uid = _user_id(session, email)
    green = _seed_scan(session, uid, label="Gel Cleanser", category="cleansers_removers")
    red = _seed_scan(
        session,
        uid,
        label="Failed Serum",
        category="serums_treatments",
        safety_score=3,
        skin_ok=False,
        harmful=RED_FLAGS,
    )
    ident = ScanHistory(
        user_id=uid,
        ingredients_text="PRODUCT: Mystery Jar\nBRAND: Acme\nINGREDIENTS:",
        skin_type="oily",
        ingredients_hash="p55b-ident",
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
    ident.analysis_source = "identity_only"
    session.add(ident)
    session.commit()
    session.refresh(ident)

    out = build_routine_candidates(
        session, user_id=uid, language="en", include_all_scans=True
    )
    items = {
        p["scan_id"]: p
        for rows in list(out["categories"].values()) + [out["unknown_category"]]
        for p in rows
    }
    assert set(items) == {green.scan_id, red.scan_id, ident.scan_id}

    assert items[green.scan_id]["passed"] is True
    assert items[green.scan_id]["selectable"] is True
    assert items[green.scan_id]["has_verdict"] is True

    assert items[red.scan_id]["passed"] is False
    assert items[red.scan_id]["selectable"] is True
    assert items[red.scan_id]["has_verdict"] is True
    assert items[red.scan_id]["safety_score"] == 3

    assert items[ident.scan_id]["selectable"] is False
    assert items[ident.scan_id]["has_verdict"] is False
    assert items[ident.scan_id]["passed"] is False

    # Red no longer counts as excluded; old fields stay.
    assert out["excluded_count"] == 0
    assert "categories" in out and "unknown_category" in out
    for p in items.values():
        for key in ("scan_id", "display_name", "brand", "last_scanned", "category"):
            assert key in p


def test_candidates_allergy_hit_listed_but_not_selectable(client, session):
    email = "p55b.cand.allergy@example.com"
    _paid(client, session, email)
    uid = _user_id(session, email)
    nia = _seed_scan(
        session,
        uid,
        label="Nia Gel",
        category="serums_treatments",
        ingredients_extra="Aqua, Niacinamide",
    )
    out = build_routine_candidates(
        session,
        user_id=uid,
        language="en",
        allergies=["niacinamide"],
        include_all_scans=True,
    )
    rows = out["categories"]["serums_treatments"]
    assert [p["scan_id"] for p in rows] == [nia.scan_id]
    assert rows[0]["selectable"] is False
    assert out["excluded_count"] == 1


# --- caution injection (unit) ------------------------------------------------------


def test_ensure_red_product_caution_injects_once_per_matching_step():
    raw = {
        "morning_steps": ["Red Serum — use at night", "Green Cleanser — rinse"],
        "night_steps": [f"Red Serum — thin layer. {CAUTION_EN}", "Green Cleanser — wash"],
        "expert_advice": "x",
    }
    out = ai_service._ensure_red_product_caution(raw, ["Red Serum"], "en")
    assert out["morning_steps"][0] == f"Red Serum — use at night {CAUTION_EN}"
    assert out["morning_steps"][1] == "Green Cleanser — rinse"
    # Already present: not duplicated.
    assert out["night_steps"][0].count(CAUTION_EN) == 1
    assert out["night_steps"][1] == "Green Cleanser — wash"
    assert out["expert_advice"] == "x"


def test_ensure_red_product_caution_noop_without_red():
    raw = {"morning_steps": ["A — x"], "night_steps": ["A — y"]}
    assert ai_service._ensure_red_product_caution(raw, [], "en") == raw


def test_caution_texts_are_exact_and_never_say_safe():
    assert ai_service.RED_PRODUCT_CAUTION_EN == CAUTION_EN
    assert ai_service.RED_PRODUCT_CAUTION_AR == CAUTION_AR
    assert "safe" not in CAUTION_EN.casefold()
    assert "آمن" not in CAUTION_AR


# --- generate_routine_from_owned_products ------------------------------------------


def _run(monkeypatch, products, context, *, morning, night, language="en"):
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
        "oily",
        products,
        language=language,
        product_scan_context=context,
    )
    return captured[0], out


@pytest.mark.parametrize(
    "language,caution", [("en", CAUTION_EN), ("ar", CAUTION_AR)]
)
def test_red_selected_has_caution_in_steps(monkeypatch, language, caution):
    context = [
        {"name": "Red Serum", "passed": False, "verdict": "red", "flags": ["Alcohol Denat"]},
        {"name": "Green Cleanser", "passed": True, "verdict": "passed", "flags": []},
    ]
    prompt, out = _run(
        monkeypatch,
        ["Red Serum", "Green Cleanser"],
        context,
        morning=["Red Serum — thin layer", "Green Cleanser — rinse"],
        night=["Red Serum — thin layer", "Green Cleanser — wash"],
        language=language,
    )
    for steps in (out["morning_steps"], out["night_steps"]):
        red_step = next(s for s in steps if s.startswith("Red Serum"))
        green_step = next(s for s in steps if s.startswith("Green Cleanser"))
        assert caution in red_step
        assert caution not in green_step
    # The prompt carries her scan facts and the exact caution line.
    assert "Red Serum: has an ingredient of concern (Alcohol Denat)" in prompt
    assert "Green Cleanser: passed her scan check" in prompt
    assert caution in prompt


def test_green_only_selection_has_no_caution(monkeypatch):
    context = [{"name": "Green Cleanser", "passed": True, "flags": []}]
    prompt, out = _run(
        monkeypatch,
        ["Green Cleanser"],
        context,
        morning=["Green Cleanser — rinse"],
        night=["Green Cleanser — wash"],
    )
    assert all(CAUTION_EN not in s for s in out["morning_steps"] + out["night_steps"])
    assert CAUTION_EN not in prompt


def test_no_context_behaves_as_before(monkeypatch):
    prompt, out = _run(
        monkeypatch,
        ["Green Cleanser"],
        None,
        morning=["Green Cleanser — rinse"],
        night=["Green Cleanser — wash"],
    )
    assert out["morning_steps"] == ["Green Cleanser — rinse"]
    assert "Scan results for her selected products" not in prompt


def test_verdict_red_without_passed_flag_counts_as_red(monkeypatch):
    _, out = _run(
        monkeypatch,
        ["Red Serum"],
        [{"name": "Red Serum", "verdict": "red", "flags": []}],
        morning=["Red Serum — use"],
        night=["Red Serum — use"],
    )
    assert CAUTION_EN in out["morning_steps"][0]


def test_fallback_steps_for_red_product_also_get_caution(monkeypatch):
    # Model ignores names -> selection fallback; red product still cautioned.
    _, out = _run(
        monkeypatch,
        ["Red Serum"],
        [{"name": "Red Serum", "passed": False, "flags": ["Alcohol Denat"]}],
        morning=["apply serum"],
        night=["apply serum"],
    )
    assert out["morning_steps"] == [f"Red Serum {CAUTION_EN}"]


# --- API -----------------------------------------------------------------------------


def test_from_products_api_red_selected_gets_caution(client, session, monkeypatch):
    def fake_generate(*, operation, model, contents, config=None):
        return SimpleNamespace(
            parsed=ai_service.SkinRoutineFromProductsResult(
                morning_steps=["Brand Failed Serum — thin layer"],
                night_steps=["Brand Failed Serum — thin layer", "Brand Gel Cleanser — wash"],
                expert_advice="x",
                missing_essential_steps=[],
            ),
            text="",
        )

    monkeypatch.setattr(ai_service, "_generate_content_logged", fake_generate)
    monkeypatch.setattr(
        "main.generate_routine_from_owned_products",
        ai_service.generate_routine_from_owned_products,
    )
    email = "p55b.api.red@example.com"
    token = _paid(client, session, email)
    uid = _user_id(session, email)
    green = _seed_scan(session, uid, label="Gel Cleanser", category="cleansers_removers")
    red = _seed_scan(
        session,
        uid,
        label="Failed Serum",
        category="serums_treatments",
        safety_score=3,
        skin_ok=False,
        harmful=RED_FLAGS,
    )
    r = client.post(
        "/routine/from-products",
        headers=auth_header(token),
        json={
            "product_ids": [green.scan_id, red.scan_id],
            "language": "en",
            "include_all_scans": True,
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    # Red is NOT excluded any more.
    assert body["excluded_count"] == 0
    assert red.scan_id not in body["excluded_ids"]
    names = [p["name"] for c in body["categories"] for p in c["products"]]
    assert any("Failed Serum" in n for n in names)
    red_steps = [
        s for s in body["morning_steps"] + body["night_steps"] if "Failed Serum" in s
    ]
    assert red_steps and all(CAUTION_EN in s for s in red_steps)
    green_steps = [
        s for s in body["morning_steps"] + body["night_steps"] if "Gel Cleanser" in s
    ]
    assert green_steps and all(CAUTION_EN not in s for s in green_steps)
