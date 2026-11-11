"""PROMPT 46B — concern codes normalize Arabic/English; goals + course non-empty."""

from __future__ import annotations

from datetime import datetime

from lib.services.care_course_builder import build_care_course, normalize_issue_codes
from lib.services.concern_normalize import normalize_concern, normalize_concerns
from lib.services.routine_goals import derive_goals_from_face_scan
from models import FaceScan


def test_normalize_arabic_and_english_aliases():
    assert normalize_concern("حبوب") == "acne"
    assert normalize_concern("acne") == "acne"
    assert normalize_concern("جفاف") == "dryness"
    assert normalize_concern("dryness") == "dryness"
    assert normalize_concerns(["حبوب", "acne", "unknown-xyz"]) == ["acne"]


def test_unknown_concern_does_not_crash():
    assert normalize_concern("???") is None
    assert normalize_concerns([None, "", "??? إنجليزي"]) == []
    assert normalize_issue_codes(["??? إنجليزي", "حبوب"]) == ["acne"]


def _scan(*, concerns: list[str]) -> FaceScan:
    return FaceScan(
        user_id=1,
        acne_score=7,
        pigmentation_score=7,
        radiance_score=7,
        overall_score=6,
        estimated_skin_age=28,
        summary="",
        advice="",
        concerns=concerns,
        scan_date=datetime.utcnow(),
    )


def test_arabic_concerns_yield_nonempty_goals():
    goals = derive_goals_from_face_scan(_scan(concerns=["حبوب", "جفاف"]))
    assert goals
    assert "acne" in goals
    assert "hydration" in goals


def test_english_concerns_yield_nonempty_goals():
    goals = derive_goals_from_face_scan(_scan(concerns=["acne", "dryness"]))
    assert goals
    assert "acne" in goals
    assert "hydration" in goals


def test_unknown_concern_falls_back_to_generic_goal():
    goals = derive_goals_from_face_scan(_scan(concerns=["??? nonsense"]))
    assert goals == ["radiance"]


def test_arabic_and_english_produce_nonempty_care_course():
    for concerns in (["حبوب", "تصبغ"], ["acne", "pigmentation"]):
        plan = build_care_course(
            overall_score=6.0,
            issue_codes=concerns,
            skin_type="combination",
            sensitivity="low",
            course_type="care",
            language="ar" if concerns[0] == "حبوب" else "en",
        )
        focus = plan.get("focus") or []
        assert focus, concerns
        cats = {str(f.get("category") or "") for f in focus}
        assert cats & {
            "serums_treatments",
            "moisturizers_barrier",
            "cleansers_removers",
            "exfoliators",
            "eye_care",
        }, cats
        for item in focus:
            assert item.get("concern")
            assert item.get("reason")
            assert isinstance(item.get("look_for"), list)
            assert len(item["look_for"]) >= 2
