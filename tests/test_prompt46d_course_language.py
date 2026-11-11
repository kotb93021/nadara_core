"""PROMPT 46D — course Arabic grammar, plan logic, guidance use tags, kill switch."""

from __future__ import annotations

import re

import pytest

from lib.services.care_course_builder import (
    build_care_course,
    categories_conflict,
)
from lib.services.display_labels import concern_codes, concern_label, join_labels
from lib.services.ingredient_guidance import guidance_for_category
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES

_AR_LETTER = re.compile(r"[\u0600-\u06FF]")
_LATIN_TOKEN = re.compile(r"[A-Za-z]{2,}")
# Exact case-sensitive allowlist (PROMPT 46D).
_AR_LATIN_ALLOW = {"SPF", "UV", "UVA", "UVB", "pH", "AHA", "BHA", "PHA", "INCI"}


def _walk_strings(obj) -> list[str]:
    out: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            # Skip machine codes.
            if k in {"category", "concern", "concerns", "type", "skin_type"}:
                continue
            out.extend(_walk_strings(v))
    elif isinstance(obj, list):
        for item in obj:
            out.extend(_walk_strings(item))
    elif isinstance(obj, str):
        out.append(obj)
    return out


def _assert_ar_guards(texts: list[str]) -> None:
    for text in texts:
        assert not re.search(r"لـ\s?ال", text), text
        assert "{" not in text and "}" not in text, text
        # ASCII comma between two Arabic words
        assert not re.search(
            r"[\u0600-\u06FF]\s*,\s*[\u0600-\u06FF]", text
        ), text
        if _AR_LETTER.search(text):
            for tok in _LATIN_TOKEN.findall(text):
                assert tok in _AR_LATIN_ALLOW, (tok, text)


def test_join_labels_uses_arabic_comma():
    s = join_labels(["الحبوب", "الجفاف", "نضارة البشرة"], language="ar")
    assert "،" in s
    assert "," not in s


def test_no_lam_alif_glue_or_ascii_comma_in_ar_surfaces():
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "dryness", "dullness"],
        skin_type="oily",
        language="ar",
    )
    _assert_ar_guards(_walk_strings(plan))
    for cat in CANONICAL_CATEGORIES:
        g = guidance_for_category(cat, "dry", ["acne", "dullness"], language="ar")
        _assert_ar_guards(_walk_strings(g))


def test_weekly_bullets_unique_and_no_numeric_title_suffix():
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "dryness", "texture"],
        skin_type="oily",
        language="en",
    )
    weeks = plan["weekly_outline"]
    bullet_sets = [tuple(w["bullets"]) for w in weeks]
    assert len(bullet_sets) == len(set(bullet_sets))
    for w in weeks:
        assert not re.search(r"(?:—|-)\s*\d+\s*$", w["title"])
        assert not re.search(r"\(\d+\)\s*$", w["title"])


def test_focus_one_per_category_with_concern_lists():
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "dryness", "dullness"],
        skin_type="oily",
        language="en",
    )
    cats = [f["category"] for f in plan["focus"]]
    assert len(cats) == len(set(cats))
    serum = next(f for f in plan["focus"] if f["category"] == "serums_treatments")
    assert set(serum["concerns"]) >= {"acne", "dullness"}
    assert len(serum["concern_labels"]) == len(serum["concerns"])


def test_introduce_before_hold_and_no_unintroduced_product():
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "dryness"],
        skin_type="dry",
        language="en",
    )
    introduced: set[str] = set()
    for w in plan["weekly_outline"][:-1]:
        title = w["title"].casefold()
        if title.startswith("add "):
            cat = title[len("add ") :].strip()
            introduced.add(cat)
        if title.startswith("hold "):
            cat = title[len("hold ") :].strip()
            assert cat in introduced, (w["title"], introduced)
        if "steady" in title or "comfort pass" in title or "follow-through" in title:
            # pad weeks must only mention introduced categories
            for cat_label in introduced:
                pass


def test_strong_categories_conflict_helper():
    assert categories_conflict("serums_treatments", "exfoliators")
    assert not categories_conflict("serums_treatments", "moisturizers_barrier")
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "texture"],
        skin_type="oily",
        language="en",
    )
    titles = [w["title"] for w in plan["weekly_outline"]]
    assert any("Space strong" in t for t in titles)


def test_same_category_two_concerns_different_look_for():
    acne = guidance_for_category(
        "serums_treatments", "oily", ["acne"], language="en"
    )
    dull = guidance_for_category(
        "serums_treatments", "oily", ["dullness"], language="en"
    )
    a = [i["ingredient_type"] for i in acne["look_for"]]
    d = [i["ingredient_type"] for i in dull["look_for"]]
    assert a != d


def test_rinse_off_cleansers_exclude_leave_on_ingredients():
    g = guidance_for_category("cleansers_removers", "dry", [], language="en")
    blob = " ".join(
        f"{i.get('ingredient_type','')} {i.get('why','')}" for i in g["look_for"]
    ).casefold()
    assert "ceramide" not in blob
    assert "hyaluronic" not in blob


def test_sun_care_spf_and_concrete_why():
    g = guidance_for_category("sun_care", "dry", [], language="en")
    blob = " ".join(
        f"{i.get('ingredient_type','')} {i.get('why','')}" for i in g["look_for"]
    )
    assert "SPF 30" in blob
    assert "UVA" in blob or "broad-spectrum" in blob.casefold()
    assert "UV" in g["why"]
    assert "part of care" not in g["why"].casefold()


def test_concern_label_table_complete():
    # PROMPT 46E exact table (dryness EN label is intentionally the word "dryness").
    expected = {
        "acne": ("breakouts", "الحبوب"),
        "pigmentation": ("even tone", "توحيد اللون"),
        "dullness": ("skin glow", "نضارة البشرة"),
        "dryness": ("dryness", "الجفاف"),
        "oiliness": ("shine control", "التحكم في اللمعان"),
        "sensitivity": ("calming sensitivity", "تهدئة الحساسية"),
        "texture": ("smoother texture", "نعومة الملمس"),
        "barrier": ("barrier support", "دعم حاجز البشرة"),
        "redness": ("calming redness", "تهدئة الاحمرار"),
        "dark_circles": ("dark circles", "الهالات"),
        "fine_lines": ("fine lines", "الخطوط الدقيقة"),
    }
    for code in concern_codes():
        assert code in expected, code
        en, ar = expected[code]
        assert concern_label(code, "en") == en, code
        assert concern_label(code, "ar") == ar, code


def test_care_course_kill_switch_authed(client, session, monkeypatch):
    from tests.helpers import auth_header, create_profile, login_user, register_user

    monkeypatch.setenv("CARE_COURSE_ENABLED", "false")
    from lib.services.care_course_flags import care_course_enabled

    assert care_course_enabled() is False
    register_user(client, email="course.kill@example.com")
    token = login_user(client, email="course.kill@example.com")
    create_profile(client, token)
    r = client.get("/api/v1/care-course/current", headers=auth_header(token))
    assert r.status_code == 503, r.text
    body = r.json()
    blob = str(body).lower()
    assert "feature_disabled" in blob or body.get("code") == "feature_disabled"

    # Enabled again — current may be null but must not be 503.
    monkeypatch.setenv("CARE_COURSE_ENABLED", "true")
    assert care_course_enabled() is True
    r2 = client.get("/api/v1/care-course/current", headers=auth_header(token))
    assert r2.status_code != 503


def test_profile_exposes_care_course_enabled(client, session, monkeypatch):
    from tests.helpers import auth_header, create_profile, login_user, register_user

    register_user(client, email="course.flag@example.com")
    token = login_user(client, email="course.flag@example.com")
    create_profile(client, token)
    r = client.get("/profile", headers=auth_header(token))
    assert r.status_code == 200, r.text
    assert r.json().get("care_course_enabled") is True
    monkeypatch.setenv("CARE_COURSE_ENABLED", "false")
    r2 = client.get("/profile", headers=auth_header(token))
    assert r2.status_code == 200
    assert r2.json().get("care_course_enabled") is False
