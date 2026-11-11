"""PROMPT 43A/46 — deterministic care-course builder."""

from __future__ import annotations

import re

import pytest

from lib.services.care_course_builder import (
    CONCERN_CODES,
    build_care_course,
    course_types_for_score,
)
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES

_BANNED = re.compile(
    r"\b(treat|cure|treatment)\b|علاجي|safe|آمن",
    re.IGNORECASE,
)


def _assert_clean_strings(obj) -> None:
    if isinstance(obj, str):
        assert "TODO(expert-review" not in obj.casefold(), obj
        if len(obj) > 3 and obj not in CONCERN_CODES and obj not in CANONICAL_CATEGORIES:
            assert _BANNED.search(obj) is None, obj
        return
    if isinstance(obj, dict):
        for v in obj.values():
            _assert_clean_strings(v)
        return
    if isinstance(obj, (list, tuple)):
        for v in obj:
            _assert_clean_strings(v)


def test_threshold_8_9_care_vs_9_0_maintenance():
    assert course_types_for_score(8.9) == ("care",)
    assert course_types_for_score(8) == ("care",)
    assert course_types_for_score(9.0) == ("maintenance",)
    assert course_types_for_score(10) == ("maintenance",)


def test_duration_rules_care_vs_maintenance():
    mild = build_care_course(
        overall_score=7.0,
        issue_codes=["dullness"],
        skin_type="normal",
        sensitivity="low",
        course_type="care",
        language="en",
    )
    assert mild["type"] == "care"
    # PROMPT 46D — outline-driven duration (default 8, up to 12).
    assert 8 <= mild["duration_weeks"] <= 12
    assert mild["duration_days"] == mild["duration_weeks"] * 7

    heavy = build_care_course(
        overall_score=4.0,
        issue_codes=["acne", "pigmentation", "dehydration", "redness"],
        skin_type="combination",
        sensitivity="medium",
        course_type="care",
        language="en",
    )
    assert 8 <= heavy["duration_weeks"] <= 12
    assert heavy["duration_days"] == heavy["duration_weeks"] * 7

    maintain = build_care_course(
        overall_score=9.5,
        issue_codes=[],
        skin_type="normal",
        sensitivity="low",
        course_type="maintenance",
        language="en",
    )
    assert 8 <= maintain["duration_weeks"] <= 12
    assert maintain["duration_days"] == maintain["duration_weeks"] * 7
    assert maintain["repeating"] is True


def test_focus_uses_product_categories_and_concerns():
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "pigmentation", "unknown_xyz"],
        skin_type="oily",
        sensitivity="low",
        course_type="care",
        language="en",
    )
    focus = plan["focus"]
    # PROMPT 46D — one focus item per category (concerns may merge).
    assert 1 <= len(focus) <= 4
    cats = [item["category"] for item in focus]
    assert len(cats) == len(set(cats))
    for item in focus:
        assert item["category"] in CANONICAL_CATEGORIES
        assert item.get("concerns")
        assert all(c in CONCERN_CODES for c in item["concerns"])
        assert len(item["look_for"]) >= 2
    _assert_clean_strings(plan)


def test_arabic_and_english_complete():
    for lang in ("en", "ar"):
        plan = build_care_course(
            overall_score=6.0,
            issue_codes=["acne"],
            skin_type="oily",
            sensitivity="low",
            course_type="care",
            language=lang,
        )
        assert plan["title"]
        assert plan["focus"]
        assert plan["weekly_outline"]
        _assert_clean_strings(plan)


def test_improvement_type_rejected():
    with pytest.raises(ValueError):
        build_care_course(
            overall_score=9.0,
            issue_codes=["dullness"],
            course_type="improvement",
            language="en",
        )
