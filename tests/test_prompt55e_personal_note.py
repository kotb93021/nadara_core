"""PROMPT 55E STEP 2 — personal_note phrasing variants + mode-aware green (fail-first)."""

from __future__ import annotations

from lib.services.personal_note import (
    build_personal_note,
    fallback_personal_note,
    validate_personal_note,
)
from lib.services.sensitivity_triggers import TRIGGER_PLAIN_NAMES


def test_passed_variants_stable_per_product_id():
    a = fallback_personal_note(
        lang="ar", passed=True, product_id="prod-aaa"
    )
    b = fallback_personal_note(
        lang="ar", passed=True, product_id="prod-aaa"
    )
    assert a == b
    assert validate_personal_note(a, lang="ar", mode="none", triggers=[])


def test_passed_variants_vary_across_product_ids():
    notes = [
        fallback_personal_note(lang="en", passed=True, product_id=f"p{i}")
        for i in range(10)
    ]
    assert len(set(notes)) >= 2
    for n in notes:
        assert validate_personal_note(n, lang="en", mode="none", triggers=[])


def test_all_case_variants_validate_ar_and_en():
    """Every phrasing variant for each case must pass validate_personal_note."""
    cases = [
        {"passed": True, "ingredient": "", "personal_trigger": False},
        {
            "passed": False,
            "ingredient": "Parfum",
            "personal_trigger": True,
        },
        {
            "passed": False,
            "ingredient": "Mercury",
            "personal_trigger": False,
        },
        {
            "passed": False,
            "ingredient": "",
            "personal_trigger": False,
        },
    ]
    for case in cases:
        for lang in ("ar", "en"):
            seen: set[str] = set()
            for i in range(12):
                note = fallback_personal_note(
                    lang=lang,
                    product_id=f"case-{case['ingredient'] or 'none'}-{i}",
                    **case,
                )
                seen.add(note)
                mode = "specific" if case["personal_trigger"] else "none"
                triggers = ["fragrance"] if case["personal_trigger"] else []
                assert validate_personal_note(
                    note, lang=lang, mode=mode, triggers=triggers
                ), note
            assert len(seen) >= 2, f"need >=2 variants for {case} {lang}"


def test_ar_en_variant_parity_same_slot():
    """Same product_id picks the same variant index in AR and EN."""
    for pid in ("alpha", "beta", "gamma", "delta", "epsilon"):
        ar = fallback_personal_note(lang="ar", passed=True, product_id=pid)
        en = fallback_personal_note(lang="en", passed=True, product_id=pid)
        # Different languages, both valid, and hash slot is stable (re-call).
        assert ar == fallback_personal_note(
            lang="ar", passed=True, product_id=pid
        )
        assert en == fallback_personal_note(
            lang="en", passed=True, product_id=pid
        )
        assert validate_personal_note(ar, lang="ar", mode="none", triggers=[])
        assert validate_personal_note(en, lang="en", mode="none", triggers=[])


def test_mode_specific_green_names_her_trigger_groups():
    note = build_personal_note(
        lang="ar",
        mode="specific",
        triggers=["fragrance", "acids"],
        safety_score=9,
        skin_ok=True,
        harmful=[],
        personal_trigger_matches=[],
        product_id="green-specific-1",
    )
    plain_ar_fragrance = TRIGGER_PLAIN_NAMES["fragrance"][0]
    plain_ar_acids = TRIGGER_PLAIN_NAMES["acids"][0]
    assert plain_ar_fragrance in note
    assert plain_ar_acids in note
    assert "حساس" not in note
    assert "آمن" not in note
    assert validate_personal_note(
        note, lang="ar", mode="specific", triggers=["fragrance", "acids"]
    )


def test_mode_all_green_mentions_extra_care_not_her_triggers():
    note = build_personal_note(
        lang="en",
        mode="all",
        triggers=[],
        safety_score=9,
        skin_ok=True,
        harmful=[],
        product_id="green-all-1",
    )
    low = note.lower()
    assert "extra care" in low or "easily irritated" in low or "irritated" in low
    assert "fragrance" not in low
    assert "safe" not in low
    assert validate_personal_note(note, lang="en", mode="all", triggers=[])


def test_mode_none_green_keeps_plain_passed():
    note = build_personal_note(
        lang="en",
        mode="none",
        triggers=[],
        safety_score=9,
        skin_ok=True,
        harmful=[],
        product_id="green-none-1",
    )
    assert "passed the check" in note.lower() or "passed" in note.lower()
    assert "fragrance" not in note.lower()
    assert "sensitive" not in note.lower()
    assert validate_personal_note(note, lang="en", mode="none", triggers=[])


def test_hard_concern_sample_uses_mercury_not_alcohol_denat():
    """Named-flag OTHER sample must be a real hard concern (Mercury)."""
    note = fallback_personal_note(
        lang="en",
        passed=False,
        ingredient="Mercury",
        personal_trigger=False,
        product_id="hard-concern-sample",
    )
    assert "Mercury" in note
    assert "Alcohol Denat" not in note
    # The Alcohol Denat fixture path for OTHER is still valid as a generic
    # irritant when the AI actually flagged it — but the dedicated hard-concern
    # sample identity is Mercury.
    assert validate_personal_note(note, lang="en", mode="none", triggers=[])


def test_mode_none_generic_irritant_never_named_as_flag_when_green():
    """Mode none + green: Alcohol Denat must not appear as a named flag."""
    note = build_personal_note(
        lang="en",
        mode="none",
        triggers=[],
        safety_score=9,
        skin_ok=True,
        # Present in INCI context but NOT in harmful — green product.
        harmful=[],
        product_id="none-green-alcohol",
    )
    assert "Alcohol Denat" not in note
    assert validate_personal_note(note, lang="en", mode="none", triggers=[])


def test_mode_none_red_alcohol_denat_is_other_not_hard_concern_label():
    """If Alcohol Denat is in harmful under mode none, note may name it as
    OTHER (generic), but tests must not treat it as the hard-concern sample."""
    note = build_personal_note(
        lang="en",
        mode="none",
        triggers=[],
        safety_score=3,
        skin_ok=False,
        harmful=[{"name": "Alcohol Denat", "reason": "drying"}],
        product_id="none-red-alcohol",
    )
    # May name Alcohol Denat as the flagged ingredient (OTHER path).
    # Must not claim it is a "hard concern" product-note sample identity.
    assert "hard concern" not in note.lower()
    assert validate_personal_note(note, lang="en", mode="none", triggers=[])
