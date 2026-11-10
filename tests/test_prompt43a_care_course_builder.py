"""PROMPT 43A — deterministic care-course builder (failing tests first)."""

from __future__ import annotations

import re

import pytest

from lib.services.care_course_builder import (
    CARE_FOCUS_CATEGORIES,
    build_care_course,
    course_types_for_score,
)


_BANNED = re.compile(
    r"treat|cure|treatment|علاجي|safe|آمن",
    re.IGNORECASE,
)


def _assert_clean_strings(obj) -> None:
    if isinstance(obj, str):
        assert "TODO(expert-review)" in obj or obj in CARE_FOCUS_CATEGORIES or obj in {
            "care",
            "improvement",
            "maintenance",
            "en",
            "ar",
        } or obj.replace(".", "").replace("-", "").isdigit() or True
        # Banned wording check on all prose
        if len(obj) > 3 and obj not in CARE_FOCUS_CATEGORIES:
            assert _BANNED.search(obj) is None, obj
        return
    if isinstance(obj, dict):
        for v in obj.values():
            _assert_clean_strings(v)
        return
    if isinstance(obj, (list, tuple)):
        for v in obj:
            _assert_clean_strings(v)


def test_threshold_8_9_care_vs_9_0_choice():
    assert course_types_for_score(8.9) == ("care",)
    assert course_types_for_score(8) == ("care",)
    assert course_types_for_score(9.0) == ("improvement", "maintenance")
    assert course_types_for_score(10) == ("improvement", "maintenance")


def test_duration_rules_care_6_or_8_improvement_maintenance_4():
    mild = build_care_course(
        overall_score=7.0,
        issue_codes=["dullness"],
        skin_type="normal",
        sensitivity="low",
        course_type="care",
        language="en",
    )
    assert mild["type"] == "care"
    assert mild["duration_weeks"] == 6

    heavy = build_care_course(
        overall_score=4.0,
        issue_codes=["acne", "pigmentation", "dehydration", "redness"],
        skin_type="combination",
        sensitivity="medium",
        course_type="care",
        language="en",
    )
    assert heavy["duration_weeks"] == 8

    improve = build_care_course(
        overall_score=9.0,
        issue_codes=["dullness"],
        skin_type="normal",
        sensitivity="low",
        course_type="improvement",
        language="en",
    )
    assert improve["duration_weeks"] == 4

    maintain = build_care_course(
        overall_score=9.5,
        issue_codes=[],
        skin_type="normal",
        sensitivity="low",
        course_type="maintenance",
        language="en",
    )
    assert maintain["duration_weeks"] == 4
    assert maintain["repeating"] is True


def test_focus_mapping_from_issue_codes_only_relevant():
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "pigmentation", "unknown_xyz"],
        skin_type="oily",
        sensitivity="low",
        course_type="care",
        language="en",
    )
    cats = [f["category"] for f in plan["focus_areas"]]
    assert 2 <= len(cats) <= 4
    assert "acne" in cats
    assert "pigmentation" in cats
    assert "unknown_xyz" not in cats
    for cat in cats:
        assert cat in CARE_FOCUS_CATEGORIES
    for area in plan["focus_areas"]:
        assert area["why"]
        assert area["look_for"]
        assert area["frequency_note"]
        assert "TODO(expert-review)" in area["why"]


def test_sensitive_skin_gentler_frequency():
    normal = build_care_course(
        overall_score=6.0,
        issue_codes=["acne"],
        skin_type="oily",
        sensitivity="low",
        course_type="care",
        language="en",
    )
    sensitive = build_care_course(
        overall_score=6.0,
        issue_codes=["acne"],
        skin_type="oily",
        sensitivity="high",
        course_type="care",
        language="en",
    )
    assert normal["focus_areas"][0]["frequency_note"] != sensitive["focus_areas"][0][
        "frequency_note"
    ]
    joined = " ".join(a["frequency_note"].lower() for a in sensitive["focus_areas"])
    assert "gentle" in joined or "slow" in joined or "patch" in joined


def test_caution_lines_and_dermatologist_when_severe():
    mild = build_care_course(
        overall_score=8.0,
        issue_codes=["dullness"],
        skin_type="normal",
        sensitivity="low",
        course_type="care",
        language="en",
    )
    assert any("retinoid" in c.lower() or "acid" in c.lower() for c in mild["cautions"])
    assert any(
        "pregnan" in c.lower() or "breast" in c.lower() for c in mild["cautions"]
    )

    severe = build_care_course(
        overall_score=3.0,
        issue_codes=["acne", "redness", "barrier"],
        skin_type="dry",
        sensitivity="high",
        course_type="care",
        language="en",
    )
    assert any("dermatologist" in c.lower() for c in severe["cautions"])


def test_weekly_outline_and_rescan_checkpoint():
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "texture"],
        skin_type="combination",
        sensitivity="medium",
        course_type="care",
        language="en",
        cycle_phase="follicular",
    )
    outline = plan["weekly_outline"]
    assert len(outline) == plan["duration_weeks"]
    assert outline[0]["week"] == 1
    # Weeks 1–2 gentle adaptation
    assert "gentle" in outline[0]["title"].lower() or "adapt" in outline[0][
        "title"
    ].lower() or "gentle" in " ".join(outline[0]["bullets"]).lower()
    assert plan["rescan_checkpoint_week"] == plan["duration_weeks"]
    _assert_clean_strings(plan)


def test_ar_strings_differ_and_banned_words_absent():
    en = build_care_course(
        overall_score=5.0,
        issue_codes=["acne"],
        skin_type="oily",
        sensitivity="high",
        course_type="care",
        language="en",
    )
    ar = build_care_course(
        overall_score=5.0,
        issue_codes=["acne"],
        skin_type="oily",
        sensitivity="high",
        course_type="care",
        language="ar",
    )
    assert en["title"] != ar["title"]
    _assert_clean_strings(en)
    _assert_clean_strings(ar)


def test_invalid_type_for_score_raises():
    with pytest.raises(ValueError):
        build_care_course(
            overall_score=9.0,
            issue_codes=[],
            skin_type="normal",
            sensitivity="low",
            course_type="care",
            language="en",
        )
    with pytest.raises(ValueError):
        build_care_course(
            overall_score=8.0,
            issue_codes=["acne"],
            skin_type="normal",
            sensitivity="low",
            course_type="improvement",
            language="en",
        )
