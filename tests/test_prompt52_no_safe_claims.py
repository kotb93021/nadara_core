"""PROMPT 52 — the app never says a product (or her routine) is safe.

1) Gemini prompts must not ask for "safe"/«آمن» wording and must carry an
   explicit ban line.
2) Server-generated user text (tier notices, error catalog, chat fallback)
   never contains forbidden safety claims.
"""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

import ai_service
from lib.services.api_errors import ERROR_CATALOG

FORBIDDEN = re.compile(
    r"\bsafe(ly|ty)?\b|\bunsafe\b|harmless|zero risk|risk-free|no risk|"
    r"آمن|آمنة|آمنين|الأمان|أمان|مفيش خطر|بدون خطر",
    re.IGNORECASE,
)
# API field name (contract) — not user copy.
_FIELD_NAMES = re.compile(r"\bsafety_score\b")
_BAN_LINE = re.compile(r"^\s*-?\s*NEVER\b.*$", re.IGNORECASE | re.MULTILINE)


def _positive_safety_words(prompt: str) -> list[str]:
    stripped = _BAN_LINE.sub("", prompt)
    stripped = _FIELD_NAMES.sub("", stripped)
    return [m.group(0) for m in FORBIDDEN.finditer(stripped)]


def _has_ban_line(prompt: str) -> bool:
    return any(
        ("safe" in m.group(0).lower() and "آمن" in m.group(0))
        for m in _BAN_LINE.finditer(prompt)
    )


def test_scan_analyze_prompt_bans_safe_verdicts():
    prompt = ai_service._scan_analyze_prompt(
        skin="oily",
        sensitivity="low",
        age_context="25-34",
        sensitivity_block="",
        ingredients_text="Aqua, Glycerin",
        reason_lang="Arabic",
    )
    assert _positive_safety_words(prompt) == []
    assert _has_ban_line(prompt), "analyze prompt needs an explicit NEVER safe/آمن line"


def test_routine_from_products_prompt_bans_safe_wording(monkeypatch):
    captured: list[str] = []

    def fake_generate(*, operation, model, contents, config=None):
        captured.append(str(contents))
        return SimpleNamespace(
            parsed=ai_service.SkinRoutineFromProductsResult(
                morning_steps=["a", "b", "c"],
                night_steps=["a", "b", "c"],
                expert_advice="x",
                missing_essential_steps=[],
            ),
            text="",
        )

    monkeypatch.setattr(ai_service, "_generate_content_logged", fake_generate)
    try:
        ai_service.generate_routine_from_owned_products(
            "oily", ["Gentle Cleanser", "Light Moisturizer"], language="ar"
        )
    except Exception:
        pass
    assert captured, "routine prompt was not built"
    prompt = captured[0]
    assert _positive_safety_words(prompt) == []
    assert _has_ban_line(prompt), "routine prompt needs an explicit NEVER safe/آمن line"


def test_routine_schema_descriptions_have_no_safe_wording():
    fields = ai_service.SkinRoutineFromProductsResult.model_fields
    for name, field in fields.items():
        assert not FORBIDDEN.search(field.description or ""), name


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_server_tier_notices_have_no_safe_claims(lang):
    import main

    # SCAN-1: web/name-lookup notice is intentionally empty (no client provenance).
    assert main._lookup_notice_for_language(lang) == ""
    texts = [
        main._identity_only_notice(lang),
        main._partial_list_notice(lang),
        main._unverified_list_notice(lang),
    ]
    for text in texts:
        assert text and not FORBIDDEN.search(text), text


def test_error_catalog_has_no_safe_claims():
    hits = [
        (code, lang, text)
        for code, by_lang in ERROR_CATALOG.items()
        for lang, text in by_lang.items()
        if FORBIDDEN.search(str(text))
    ]
    assert hits == []


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_chat_safety_fallback_has_no_safe_claims(lang):
    from lib.services.chat_safety_assurance import safety_assurance_fallback

    assert not FORBIDDEN.search(safety_assurance_fallback(language=lang))
