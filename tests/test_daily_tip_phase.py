"""Daily tip phase-lock: retry, deterministic fallback, no bad cache."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

import ai_service
from ai_service import (
    _DAILY_TIP_PHASE_FALLBACKS,
    _daily_tip_phase_fallback,
    _tip_mentions_wrong_phase,
    generate_daily_tip,
)
from content_cache import daily_tip_cache

PHASES = ("menstrual", "follicular", "ovulation", "luteal")
LANGS = ("ar", "en")


def _fake_response(tip: str) -> SimpleNamespace:
    return SimpleNamespace(
        parsed=SimpleNamespace(tip=tip),
        text=json.dumps({"tip": tip}),
    )


@pytest.fixture(autouse=True)
def _clear_tip_cache():
    daily_tip_cache.clear()
    yield
    daily_tip_cache.clear()


def test_first_contradicts_retry_ok_uses_retry(monkeypatch):
    calls: list[str] = []

    def _fake_generate(*, operation, model, contents, config):
        calls.append(contents)
        if len(calls) == 1:
            # Wrong phase while locked to luteal.
            return _fake_response(
                "During ovulation your glow peaks — lean into rich oils."
            )
        return _fake_response(
            "Keep textures light tonight and cleanse gently for oil balance."
        )

    monkeypatch.setattr(ai_service, "_generate_content_logged", _fake_generate)

    tip = generate_daily_tip(
        "oily",
        "luteal",
        language="en",
        country_code="EG",
        user_name="Sara",
    )

    assert len(calls) == 2
    assert "PREVIOUS DRAFT WAS REJECTED" in calls[1]
    assert tip == "Keep textures light tonight and cleanse gently for oil balance."
    assert _tip_mentions_wrong_phase(tip, "luteal") == []

    # Successful tip is cached as a normal generation (no model call on repeat).
    calls.clear()
    tip_cached = generate_daily_tip(
        "oily",
        "luteal",
        language="en",
        country_code="EG",
        user_name="Sara",
    )
    assert calls == []
    assert tip_cached == tip


def test_both_contradict_returns_fallback_not_cached(monkeypatch, capsys):
    def _always_bad(*, operation, model, contents, config):
        return _fake_response(
            "This is peak ovulation — celebrate with a brightening serum."
        )

    monkeypatch.setattr(ai_service, "_generate_content_logged", _always_bad)

    tip = generate_daily_tip(
        "combination",
        "menstrual",
        language="en",
        country_code="EG",
        user_name="Nour",
    )

    expected = _daily_tip_phase_fallback("menstrual", "en")
    assert tip == expected
    assert _tip_mentions_wrong_phase(tip, "menstrual") == []
    assert "ovulation" not in tip.casefold()

    logged = capsys.readouterr().out
    assert "fallback=true" in logged
    assert "wrong_phase tip still invalid after retry" in logged

    # Fallback must not be stored as a normal generated tip — repeat still
    # invokes the model path (mock), not a cache hit of the bad/fallback text.
    call_count = {"n": 0}

    def _counting_bad(*, operation, model, contents, config):
        call_count["n"] += 1
        return _fake_response(
            "This is peak ovulation — celebrate with a brightening serum."
        )

    monkeypatch.setattr(ai_service, "_generate_content_logged", _counting_bad)
    tip2 = generate_daily_tip(
        "combination",
        "menstrual",
        language="en",
        country_code="EG",
        user_name="Nour",
    )
    assert tip2 == expected
    assert call_count["n"] == 2  # first + retry again; nothing served from cache


@pytest.mark.parametrize("phase", PHASES)
@pytest.mark.parametrize("lang", LANGS)
def test_each_phase_has_fallback_both_languages(phase: str, lang: str):
    tip = _daily_tip_phase_fallback(phase, lang)
    assert tip
    assert tip == _DAILY_TIP_PHASE_FALLBACKS[phase][lang]
    assert _tip_mentions_wrong_phase(tip, phase) == []
    # Must not name any foreign phase labels.
    for other in PHASES:
        if other == phase:
            continue
        for label in ai_service._PHASE_ALLOWED_LABELS[other]:
            if re_fullmatch_ascii(label):
                assert not contains_word(tip, label), (phase, lang, other, label)
            else:
                assert label.casefold() not in tip.casefold(), (
                    phase,
                    lang,
                    other,
                    label,
                )


def re_fullmatch_ascii(label: str) -> bool:
    import re

    return bool(re.fullmatch(r"[a-z0-9][a-z0-9 '\-]*", label.casefold()))


def contains_word(text: str, label: str) -> bool:
    import re

    return bool(re.search(rf"\b{re.escape(label.casefold())}\b", text.casefold()))
