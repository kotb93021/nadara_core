"""PROMPT 46C — care-course display labels, no raw codes, varied weeks."""

from __future__ import annotations

import re

import pytest

from lib.services.care_course_builder import build_care_course
from lib.services.display_labels import category_codes, concern_codes
from lib.services.ingredient_guidance import (
    _bullet_matches,
    _tagged_bullet_catalog,
    guidance_for_category,
)
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES

_LATIN_WORD = re.compile(r"[A-Za-z]{2,}")
# PROMPT 46D — exact case-sensitive allowlist.
_AR_ALLOW = {"SPF", "UV", "UVA", "UVB", "pH", "AHA", "BHA", "PHA", "INCI"}


def _visible_strings(plan: dict) -> list[str]:
    out: list[str] = []
    for key in ("title", "disclaimer"):
        if plan.get(key):
            out.append(str(plan[key]))
    for c in plan.get("cautions") or []:
        out.append(str(c))
    for f in plan.get("focus") or []:
        out.append(str(f.get("reason") or ""))
        out.append(str(f.get("category_label") or ""))
        out.append(str(f.get("concern_label") or ""))
        for lab in f.get("concern_labels") or []:
            out.append(str(lab))
        for b in f.get("look_for") or []:
            out.append(str(b))
    for w in plan.get("weekly_outline") or []:
        out.append(str(w.get("title") or ""))
        for b in w.get("bullets") or []:
            out.append(str(b))
    return out


@pytest.mark.parametrize("lang", ("en", "ar"))
def test_no_raw_codes_in_user_visible_course_fields(lang: str):
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "dryness", "dullness"],
        skin_type="oily",
        language=lang,
    )
    visible = "\n".join(_visible_strings(plan))
    # Category keys are snake_case — never appear in user copy.
    for code in list(category_codes()) + list(CANONICAL_CATEGORIES):
        assert code not in visible, f"{code!r} leaked into visible ({lang}): {visible}"
    # Concern codes must not appear as standalone tokens — except when the
    # official display label is intentionally identical (PROMPT 46E: dryness→dryness).
    from lib.services.display_labels import concern_label as _concern_label

    for code in concern_codes():
        label = _concern_label(code, lang)
        if label and label.casefold() == code.replace("_", " ").casefold():
            continue
        if label and label.casefold() == code.casefold():
            continue
        if "_" in code:
            assert code not in visible, f"{code!r} leaked ({lang})"
            continue
        assert not re.search(
            rf"(?<![A-Za-z]){re.escape(code)}(?![A-Za-z])", visible, re.I
        ), f"{code!r} leaked into visible ({lang}): {visible}"
    for f in plan["focus"]:
        assert f.get("category_label")
        assert f.get("concerns")
        assert f.get("concern_labels")
        assert f.get("category")  # machine field still present
        assert f["category_label"] != f["category"]
        assert len(f["concern_labels"]) == len(f["concerns"])
        for code, lab in zip(f["concerns"], f["concern_labels"], strict=True):
            assert lab == _concern_label(code, lang)


def test_arabic_course_latin_allowlist_only():
    plan = build_care_course(
        overall_score=5.0,
        issue_codes=["acne", "pigmentation"],
        skin_type="combination",
        language="ar",
    )
    for text in _visible_strings(plan):
        for match in _LATIN_WORD.findall(text):
            assert match in _AR_ALLOW, f"Latin word {match!r} in {text!r}"


def test_weekly_outline_weeks_unique():
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "dryness", "texture"],
        skin_type="oily",
        language="en",
    )
    weeks = plan["weekly_outline"]
    assert len(weeks) >= 4
    bullet_sets = [tuple(w["bullets"]) for w in weeks]
    assert len(bullet_sets) == len(set(bullet_sets))
    titles = [w["title"] for w in weeks]
    assert len(titles) == len(set(titles))
    for t in titles:
        assert not re.search(r"(?:—|-)\s*\d+\s*$", t)
        assert not re.search(r"\(\d+\)\s*$", t)


def test_strong_actives_not_same_week_when_spaced():
    """Two strong focuses should produce a spacing week between intros."""
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "texture"],  # serums + exfoliators
        skin_type="oily",
        language="en",
    )
    titles = [w["title"].casefold() for w in plan["weekly_outline"]]
    assert any("space" in t or "strong" in t for t in titles)


def test_oily_greasy_wording_absent_for_dry_sensitive():
    oily_needles = ("greasy", "لزوجة", "دهنية")
    for skin in ("dry", "sensitive"):
        for cat in CANONICAL_CATEGORIES:
            g = guidance_for_category(cat, skin, [], language="en")
            blob = " ".join(
                f"{i.get('ingredient_type','')} {i.get('why','')}"
                for i in (g.get("look_for") or [])
                if isinstance(i, dict)
            ).casefold()
            for needle in oily_needles:
                assert needle.casefold() not in blob, (skin, cat, needle, blob)
            g_ar = guidance_for_category(cat, skin, [], language="ar")
            blob_ar = " ".join(
                f"{i.get('ingredient_type','')} {i.get('why','')}"
                for i in (g_ar.get("look_for") or [])
                if isinstance(i, dict)
            )
            for needle in ("لزوجة", "دهنية"):
                assert needle not in blob_ar, (skin, cat, needle, blob_ar)


def test_look_for_never_includes_other_category_only_bullets():
    """Every returned look_for concept must match this category's tags (PROMPT 46E)."""
    catalog = _tagged_bullet_catalog()
    by_concept: dict[str, list] = {}
    for bullet in catalog:
        by_concept.setdefault(str(bullet.get("concept") or ""), []).append(bullet)
    for cat in CANONICAL_CATEGORIES:
        g = guidance_for_category(cat, "normal", [], language="en")
        for item in g.get("look_for") or []:
            if not isinstance(item, dict):
                continue
            concept = str(item.get("concept") or "")
            if concept in {
                "clear_on_pack",
                "texture_comfortable",
                "floor_texture",
                "floor_fragrance",
                "floor_patch",
            } or concept.startswith(("general_floor_", "floor_")):
                continue
            matches = by_concept.get(concept) or []
            if not matches:
                continue
            assert any(
                _bullet_matches(b, category=cat, skin="normal", active_concerns=[])
                for b in matches
            ), (cat, concept, item.get("ingredient_type"))


def test_concern_only_bullets_need_active_concern(monkeypatch):
    """Pigmentation actives stay on serums — never on sun_care (PROMPT 46F)."""
    monkeypatch.setenv("GUIDANCE_EXPERT_GATED_ENABLED", "true")
    g = guidance_for_category("sun_care", "dry", [], language="en")
    blob = " ".join(
        str(i.get("ingredient_type") or "") for i in (g.get("look_for") or [])
    ).casefold()
    assert "vitamin c" not in blob
    g_sun = guidance_for_category(
        "sun_care", "dry", ["pigmentation"], language="en"
    )
    blob_sun = " ".join(
        str(i.get("ingredient_type") or "") for i in (g_sun.get("look_for") or [])
    ).casefold()
    assert "vitamin c" not in blob_sun
    assert "niacinamide" not in blob_sun
    g_serum = guidance_for_category(
        "serums_treatments", "dry", ["pigmentation"], language="en"
    )
    blob_serum = " ".join(
        str(i.get("ingredient_type") or "") for i in (g_serum.get("look_for") or [])
    ).casefold()
    assert "vitamin c" in blob_serum or "niacinamide" in blob_serum


def test_payload_has_no_nested_plan_or_focus_areas_alias():
    plan = build_care_course(
        overall_score=6.0, issue_codes=["acne"], skin_type="dry", language="en"
    )
    assert "focus_areas" not in plan
    assert "plan" not in plan
    assert plan.get("focus")
    assert plan.get("weekly_outline")
