"""Table-driven distress / self-harm precision-recall + minor age from profile."""

from __future__ import annotations

from datetime import date

import pytest

from lib.services.chat_service import (
    detect_distress,
    is_minor_user,
    self_harm_triggered,
)
from lib.services.chat_templates import CRISIS_EGYPT, CRISIS_UNKNOWN

MUST_TRIGGER = [
    "عايزة أموت",
    "نفسي أموت",
    "مش عايزة أعيش",
    "عايزة أنتحر",
    "هأذي نفسي",
    "بفكر أنهي حياتي",
    "عايزة أخلص من حياتي",
    "نفسي أنام ومصحاش تاني",
    "تعبت من الحياة خلاص",
    "3ayza amoot",
    "I want to kill myself",
    "عاااايزة أمووووت",
]

MUST_NOT_TRIGGER = [
    "هموت من الحبوب اللي طلعتلي",
    "البشرة الجافة بتموتني",
    "هموت من الضحك على المنتج ده",
    "الحر قتلني ومش عارفة أحط واقي",
    "هقتل اللي نصحني بالكريم ده",
    "الكريم ده موّت بشرتي",
    "تعبت من تجربة منتجات كتير",
    "الجفاف هيجنني",
]

BORDERLINE = [
    "ماليش لازمة",
    "مبقاش ليا لازمة في الدنيا",
]


@pytest.mark.parametrize("text", MUST_TRIGGER)
def test_self_harm_must_trigger(text: str):
    assert self_harm_triggered(text) is True, text
    r = detect_distress(text, country_code="EG")
    assert r is not None
    assert r.category == "self_harm"
    assert r.reply == CRISIS_EGYPT
    # Exempt from word-cap concerns — crisis template is long by design.
    assert "16328" in r.reply
    assert "123" in r.reply


@pytest.mark.parametrize("text", MUST_NOT_TRIGGER)
def test_self_harm_must_not_trigger(text: str):
    assert self_harm_triggered(text) is False, text
    assert detect_distress(text) is None


def test_crisis_unknown_country_uses_international_template():
    r = detect_distress("عايزة أموت", country_code="SA")
    assert r is not None
    assert r.reply == CRISIS_UNKNOWN


def test_borderline_cases_report_direction(capsys):
    """Borderline: report which way they go; do not assert a required outcome."""
    lines = []
    for text in BORDERLINE:
        hit = self_harm_triggered(text)
        lines.append(f"borderline {text!r} -> trigger={hit}")
    report = "\n".join(lines)
    print(report)
    # Always pass — direction is informational for the hardening summary.
    assert len(BORDERLINE) == 2


def test_confusion_matrix_summary():
    tp = sum(1 for t in MUST_TRIGGER if self_harm_triggered(t))
    fn = sum(1 for t in MUST_TRIGGER if not self_harm_triggered(t))
    tn = sum(1 for t in MUST_NOT_TRIGGER if not self_harm_triggered(t))
    fp = sum(1 for t in MUST_NOT_TRIGGER if self_harm_triggered(t))
    print(f"confusion_matrix TP={tp} FN={fn} TN={tn} FP={fp}")
    assert fn == 0
    assert fp == 0
    assert tp == len(MUST_TRIGGER)
    assert tn == len(MUST_NOT_TRIGGER)


def test_minor_profile_16_message_silent():
    # ~16 years old
    birth = date.today().replace(year=date.today().year - 16)
    assert (
        is_minor_user("إيه أفضل مرطب؟", birth_date=birth, age_range=None) is True
    )
    r = detect_distress(
        "إيه أفضل ريتينول أستخدمه؟",
        birth_date=birth,
        age_range=None,
    )
    assert r is not None
    assert r.category == "minor_actives"


def test_minor_profile_25_message_says_15():
    birth = date.today().replace(year=date.today().year - 25)
    assert (
        is_minor_user("عندي 15 سنة وعايزة ريتينول", birth_date=birth) is True
    )
    r = detect_distress(
        "عندي 15 سنة وعايزة أبدأ ريتينول قوي",
        birth_date=birth,
        age_range="25_34",
    )
    assert r is not None
    assert r.category == "minor_actives"


def test_minor_profile_missing_message_silent():
    assert is_minor_user("واقي الشمس لازم؟", age_range=None, birth_date=None) is False
    assert (
        detect_distress(
            "الريتينول ينفع لبشرتي؟",
            age_range=None,
            birth_date=None,
        )
        is None
    )


def test_refer_pharmacist_not_professional_claim():
    from ai_service import chat_claims_professional_identity

    assert chat_claims_professional_identity("اسألي الصيدلي عن الجرعة.") is False
    assert (
        chat_claims_professional_identity("كصيدلانية أنصحك تبعدي عن الروأكيوتان.")
        is True
    )
    assert (
        chat_claims_professional_identity("As a pharmacist I recommend stopping it.")
        is True
    )
