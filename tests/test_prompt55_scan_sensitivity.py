"""PROMPT 55A Step 3 — scan behaviour by sensitivity mode (fake AI outputs)."""

from __future__ import annotations

from lib.services.sensitivity_triggers import apply_sensitivity_postprocess


def _fake(harmful, score=5, skin_ok=False):
    return {
        "safety_score": score,
        "skin_type_compatibility": skin_ok,
        "harmful_ingredients": harmful,
        "medical_verdict": "",
        "natural_tip": "",
        "recommended_alternatives": [],
    }


ING = "Aqua, Parfum, Glycerin, Mercury"


def test_mode_none_drops_parfum_and_goes_green_if_only_sensitizer():
    raw = _fake([{"name": "Parfum", "reason": "irritant"}], score=5, skin_ok=False)
    out = apply_sensitivity_postprocess(
        raw, "Aqua, Parfum, Glycerin", mode="none", triggers=[], language="en"
    )
    assert out["harmful_ingredients"] == []
    assert out["personal_trigger_matches"] == []
    assert out["safety_score"] >= 7
    assert out["skin_type_compatibility"] is True


def test_mode_specific_fragrance_keeps_parfum_red():
    raw = _fake([{"name": "Parfum", "reason": "irritant"}], score=8, skin_ok=True)
    out = apply_sensitivity_postprocess(
        raw,
        "Aqua, Parfum, Glycerin",
        mode="specific",
        triggers=["fragrance"],
        language="en",
    )
    names = [h["name"].casefold() for h in out["harmful_ingredients"]]
    assert any("parfum" in n for n in names)
    assert out["personal_trigger_matches"]
    assert out["personal_trigger_matches"][0]["code"] == "fragrance"
    assert out["safety_score"] <= 6
    assert out["skin_type_compatibility"] is False


def test_mode_specific_vitamin_c_drops_parfum():
    raw = _fake([{"name": "Parfum", "reason": "irritant"}], score=5, skin_ok=False)
    out = apply_sensitivity_postprocess(
        raw,
        "Aqua, Parfum, Glycerin",
        mode="specific",
        triggers=["vitamin_c"],
        language="en",
    )
    assert out["harmful_ingredients"] == []
    assert out["personal_trigger_matches"] == []
    assert out["safety_score"] >= 7


def test_mode_all_keeps_parfum_as_today():
    raw = _fake([{"name": "Parfum", "reason": "irritant"}], score=5, skin_ok=False)
    out = apply_sensitivity_postprocess(
        raw, "Aqua, Parfum, Glycerin", mode="all", triggers=[], language="en"
    )
    assert len(out["harmful_ingredients"]) == 1
    assert out["harmful_ingredients"][0]["name"] == "Parfum"
    assert out["personal_trigger_matches"] == []
    assert out["safety_score"] == 5


def test_hard_concern_mercury_stays_in_all_modes():
    raw = _fake([{"name": "Mercury", "reason": "prohibited"}], score=2, skin_ok=False)
    for mode, triggers in (
        ("none", []),
        ("specific", ["fragrance"]),
        ("all", []),
    ):
        out = apply_sensitivity_postprocess(
            raw, "Aqua, Mercury", mode=mode, triggers=triggers, language="en"
        )
        names = [h["name"].casefold() for h in out["harmful_ingredients"]]
        assert "mercury" in names, mode
        assert out["personal_trigger_matches"] == []


def test_specific_adds_match_even_if_model_missed_it():
    raw = _fake([], score=9, skin_ok=True)
    out = apply_sensitivity_postprocess(
        raw,
        "Aqua, Linalool, Glycerin",
        mode="specific",
        triggers=["fragrance"],
        language="en",
    )
    assert out["personal_trigger_matches"]
    assert any("linalool" in h["name"].casefold() for h in out["harmful_ingredients"])
    assert out["skin_type_compatibility"] is False
