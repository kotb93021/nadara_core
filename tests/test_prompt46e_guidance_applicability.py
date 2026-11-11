"""PROMPT 46E — guidance applicability tags, concept uniqueness, Arabic tokens, docs freshness."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from lib.services.care_course_builder import build_care_course
from lib.services.display_labels import concern_label
from lib.services.ingredient_guidance import (
    _bullet_matches,
    _tagged_bullet_catalog,
    guidance_for_category,
)
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES

ROOT = Path(__file__).resolve().parents[1]


def _regen_mod():
    import importlib.util

    path = ROOT / "scripts" / "regen_guidance_matrix.py"
    spec = importlib.util.spec_from_file_location("regen_guidance_matrix", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def render_matrix() -> str:
    return _regen_mod().render_matrix()


def render_bullets() -> str:
    return _regen_mod().render_bullets()
_SKINS = ("oily", "dry", "combination", "normal", "sensitive", "unknown")
_LANGS = ("en", "ar")

_BAD_AR_TOKENS = (
    "أرفع",
    "الباهتة",
    "السرفكتانت",
)
_LAM_LATIN = re.compile(r"لـ\s*[A-Za-z]")

_EXPECTED_LABELS = {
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


def _walk_strings(obj) -> list[str]:
    out: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in {"category", "concern", "concerns", "type", "skin_type", "concept"}:
                continue
            out.extend(_walk_strings(v))
    elif isinstance(obj, list):
        for item in obj:
            out.extend(_walk_strings(item))
    elif isinstance(obj, str):
        out.append(obj)
    return out


@pytest.mark.parametrize("category", CANONICAL_CATEGORIES)
@pytest.mark.parametrize("skin", _SKINS)
@pytest.mark.parametrize("lang", _LANGS)
def test_look_for_unique_concepts_and_min_four(category: str, skin: str, lang: str, monkeypatch):
    # PROMPT 46F — gate ON keeps the prior ≥4 floor; gate-off covered in 46F tests (≥3).
    monkeypatch.setenv("GUIDANCE_EXPERT_GATED_ENABLED", "true")
    g = guidance_for_category(category, skin, [], language=lang)
    look = g.get("look_for") or []
    assert len(look) >= 4, (category, skin, lang, len(look))
    concepts = [str(i.get("concept") or "") for i in look]
    assert all(concepts), (category, skin, lang, concepts)
    assert len(concepts) == len(set(concepts)), (category, skin, lang, concepts)


@pytest.mark.parametrize("category", CANONICAL_CATEGORIES)
@pytest.mark.parametrize("skin", _SKINS)
def test_no_bullet_outside_its_category_tags(category: str, skin: str):
    catalog = _tagged_bullet_catalog()
    by_concept: dict[str, list[dict]] = {}
    for b in catalog:
        by_concept.setdefault(str(b.get("concept") or ""), []).append(b)
    g = guidance_for_category(category, skin, [], language="en")
    for item in g.get("look_for") or []:
        concept = str(item.get("concept") or "")
        # Universal / synthesized floor fallbacks (PROMPT 46F).
        if concept in {
            "clear_on_pack",
            "texture_comfortable",
            "floor_texture",
            "floor_fragrance",
            "floor_patch",
        } or concept.startswith("general_floor_") or concept.startswith("floor_"):
            continue
        matches = by_concept.get(concept) or []
        if not matches:
            # Floor/general synthesized concepts are category-scoped at add time.
            continue
        assert any(
            _bullet_matches(b, category=category, skin=skin, active_concerns=[])
            for b in matches
        ), (category, skin, concept, item.get("ingredient_type"))


def test_leave_on_ingredients_not_on_cleansers():
    g = guidance_for_category("cleansers_removers", "dry", [], language="en")
    blob = " ".join(
        f"{i.get('ingredient_type','')} {i.get('why','')}" for i in g["look_for"]
    ).casefold()
    assert "ceramide" not in blob
    assert "hyaluronic" not in blob
    assert "niacinamide" not in blob


def test_niacinamide_pores_not_under_eye_or_masks():
    for cat in ("eye_care", "masks_extras", "cleansers_removers"):
        g = guidance_for_category(cat, "oily", [], language="en")
        blob = " ".join(i.get("ingredient_type", "") for i in g["look_for"]).casefold()
        assert "niacinamide" not in blob, cat


def test_concern_label_table_exact():
    for code, (en, ar) in _EXPECTED_LABELS.items():
        assert concern_label(code, "en") == en, code
        assert concern_label(code, "ar") == ar, code


def test_focus_prefix_is_focus_not_goal():
    for lang, prefix, banned in (
        ("en", "Focus:", "Goal:"),
        ("ar", "التركيز:", "الهدف:"),
    ):
        plan = build_care_course(
            overall_score=6.0,
            issue_codes=["acne", "dryness", "dullness"],
            skin_type="oily",
            language=lang,
        )
        blob = "\n".join(_walk_strings(plan))
        assert prefix in blob, lang
        assert banned not in blob, lang


def test_hold_only_after_intro_and_consistency_is_real():
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "dryness"],
        skin_type="dry",
        language="en",
    )
    introduced: set[str] = set()
    titles = [w["title"] for w in plan["weekly_outline"]]
    assert not any("pad" in t.casefold() or "filler" in t.casefold() for t in titles)
    for w in plan["weekly_outline"][:-1]:
        title = w["title"]
        low = title.casefold()
        if low.startswith("add "):
            introduced.add(title[len("Add ") :].strip())
        if low.startswith("hold "):
            cat = title[len("Hold ") :].strip()
            assert cat in introduced, (title, introduced)
        if "consistency" in low:
            blob = " ".join(w["bullets"]).casefold()
            assert "sunscreen" in blob or "cleanser" in blob or "moisturizer" in blob


def test_arabic_forbidden_tokens_guard():
    hits: list[str] = []
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "dryness", "dullness", "sensitivity"],
        skin_type="sensitive",
        language="ar",
    )
    texts = _walk_strings(plan)
    for cat in CANONICAL_CATEGORIES:
        texts.extend(
            _walk_strings(
                guidance_for_category(cat, "sensitive", ["acne"], language="ar")
            )
        )
    for text in texts:
        for tok in _BAD_AR_TOKENS:
            if tok in text:
                hits.append(f"{tok} :: {text}")
        if _LAM_LATIN.search(text):
            hits.append(f"لـ+Latin :: {text}")
    assert not hits, hits


def test_guidance_matrix_freshness():
    path = ROOT / "docs" / "GUIDANCE_MATRIX.md"
    committed = path.read_text(encoding="utf-8")
    generated = render_matrix()
    assert committed == generated, "run scripts/regen_guidance_matrix"


def test_guidance_bullets_freshness():
    path = ROOT / "docs" / "GUIDANCE_BULLETS.md"
    assert path.is_file(), "run scripts/regen_guidance_matrix"
    committed = path.read_text(encoding="utf-8")
    generated = render_bullets()
    assert committed == generated, "run scripts/regen_guidance_matrix"


def test_guidance_matrix_header_prompt_46e():
    # Header advances with each regen prompt; 46F supersedes 46E.
    text = (ROOT / "docs" / "GUIDANCE_MATRIX.md").read_text(encoding="utf-8")
    assert "PROMPT 46" in text.splitlines()[0]
