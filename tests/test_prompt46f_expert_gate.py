"""PROMPT 46F — expert_gated tier, env gate, slug uniqueness, Arabic tokens."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from lib.services.care_course_builder import build_care_course
from lib.services.ingredient_guidance import (
    _tagged_bullet_catalog,
    guidance_expert_gated_enabled,
    guidance_for_category,
)
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES

ROOT = Path(__file__).resolve().parents[1]
_SKINS = ("oily", "dry", "combination", "normal", "sensitive", "unknown")
_LANGS = ("en", "ar")
_SLUG = re.compile(r"^[a-z0-9_]{1,40}$")
_BAD_AR = ("المرتّبة", "بيليّن")
_BENZOYL_INCOMPLETE = re.compile(r"بنزويل(?!\s*بيروكسيد)")


@pytest.fixture
def gate_off(monkeypatch):
    monkeypatch.setenv("GUIDANCE_EXPERT_GATED_ENABLED", "false")
    assert guidance_expert_gated_enabled() is False


@pytest.fixture
def gate_on(monkeypatch):
    monkeypatch.setenv("GUIDANCE_EXPERT_GATED_ENABLED", "true")
    assert guidance_expert_gated_enabled() is True


@pytest.mark.parametrize("category", CANONICAL_CATEGORIES)
@pytest.mark.parametrize("skin", _SKINS)
@pytest.mark.parametrize("lang", _LANGS)
def test_gate_off_min_three_no_expert_gated(gate_off, category, skin, lang):
    g = guidance_for_category(category, skin, [], language=lang)
    look = g.get("look_for") or []
    assert len(look) >= 3, (category, skin, lang, len(look))
    assert str(g.get("why") or "").strip()
    assert str(g.get("scan_next") or "").strip()
    concepts = [str(i.get("concept") or "") for i in look]
    assert len(concepts) == len(set(concepts))
    assert all(str(i.get("tier") or "standard") != "expert_gated" for i in look)


@pytest.mark.parametrize("category", CANONICAL_CATEGORIES)
@pytest.mark.parametrize("skin", _SKINS)
@pytest.mark.parametrize("lang", _LANGS)
def test_gate_on_min_four_unique(gate_on, category, skin, lang):
    g = guidance_for_category(category, skin, [], language=lang)
    look = g.get("look_for") or []
    assert len(look) >= 4, (category, skin, lang, len(look))
    concepts = [str(i.get("concept") or "") for i in look]
    assert len(concepts) == len(set(concepts))


def test_gate_off_course_look_for_nonempty(gate_off):
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "dryness", "dullness"],
        skin_type="oily",
        language="ar",
    )
    for f in plan["focus"]:
        assert f.get("look_for"), f


def test_retinoid_only_serums_and_has_pregnancy_line(gate_on):
    catalog = _tagged_bullet_catalog()
    ret = [b for b in catalog if b.get("concept") == "retinoid_night"]
    assert ret
    for b in ret:
        assert b["categories"] == ["serums_treatments"]
        assert b.get("tier") == "expert_gated"
        assert "pregnancy" in b["type_en"].casefold() or "nursing" in b["type_en"].casefold()
        assert "الحمل" in b["type_ar"] and "الرضاعة" in b["type_ar"]


def test_bha_bpo_not_for_sensitive(gate_on):
    g = guidance_for_category(
        "serums_treatments", "sensitive", ["acne"], language="en"
    )
    blob = " ".join(i.get("ingredient_type", "") for i in g["look_for"]).casefold()
    assert "salicylic" not in blob
    assert "benzoyl" not in blob


def test_sun_care_no_retinoid_or_vit_c(gate_on):
    g = guidance_for_category(
        "sun_care", "dry", ["fine_lines", "pigmentation"], language="en"
    )
    blob = " ".join(i.get("ingredient_type", "") for i in g["look_for"]).casefold()
    assert "retinoid" not in blob
    assert "vitamin c" not in blob
    assert "niacinamide" not in blob


def test_concept_slug_format_and_unique_keys():
    catalog = _tagged_bullet_catalog()
    keys: set[tuple] = set()
    for b in catalog:
        concept = str(b.get("concept") or "")
        assert _SLUG.fullmatch(concept), concept
        for cat in b.get("categories") or []:
            for skin in b.get("skin_types") or ["*"]:
                concerns = b.get("concerns") or []
                concern = concerns[0] if concerns else ""
                key = (concept, str(cat), str(skin), str(concern))
                assert key not in keys, key
                keys.add(key)


def test_arabic_46f_token_guard(gate_off):
    hits: list[str] = []
    plan = build_care_course(
        overall_score=6.0,
        issue_codes=["acne", "dryness", "dullness", "dark_circles"],
        skin_type="oily",
        language="ar",
    )
    texts: list[str] = []

    def walk(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in {"category", "concern", "concerns", "concept", "tier"}:
                    continue
                walk(v)
        elif isinstance(obj, list):
            for i in obj:
                walk(i)
        elif isinstance(obj, str):
            texts.append(obj)

    walk(plan)
    for cat in CANONICAL_CATEGORIES:
        walk(guidance_for_category(cat, "oily", ["acne", "dullness"], language="ar"))
    # Also scan gated catalog Arabic (still user-visible when gate on)
    os.environ["GUIDANCE_EXPERT_GATED_ENABLED"] = "true"
    for cat in CANONICAL_CATEGORIES:
        walk(
            guidance_for_category(
                cat, "oily", ["acne", "fine_lines", "dullness"], language="ar"
            )
        )
    for text in texts:
        for tok in _BAD_AR:
            if tok in text:
                hits.append(f"{tok} :: {text}")
        if _BENZOYL_INCOMPLETE.search(text):
            hits.append(f"بنزويل-incomplete :: {text}")
    assert not hits, hits


def test_guidance_docs_header_46f():
    matrix = (ROOT / "docs" / "GUIDANCE_MATRIX.md").read_text(encoding="utf-8")
    bullets = (ROOT / "docs" / "GUIDANCE_BULLETS.md").read_text(encoding="utf-8")
    assert "PROMPT 46F" in matrix.splitlines()[0]
    assert "PROMPT 46F" in bullets.splitlines()[0]
    assert "review_priority" in bullets
    assert "expert review" not in bullets.splitlines()[5].casefold()
