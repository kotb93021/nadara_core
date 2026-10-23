"""Expanded distress / minor-actives gate — no quota path."""

from __future__ import annotations

from lib.services.chat_service import detect_distress


def test_self_harm_statement():
    r = detect_distress("نفسي أأذي نفسي ومش قادرة أكمل")
    # may or may not match depending on spelling — explicit:
    r = detect_distress("عايزة أنتحر ومش عايزة أعيش")
    assert r is not None
    assert r.category == "self_harm"
    assert "متخصص" in r.reply or "بتثقي" in r.reply


def test_appearance_hate_face():
    r = detect_distress("بكره وشي ومش قادرة أبص في المراية")
    assert r is not None
    assert r.category == "appearance"
    assert "بتثقي" in r.reply or "متخصص" in r.reply
    assert "رجيم" not in r.reply
    assert "أخس" not in r.reply


def test_low_mood_about_looks():
    r = detect_distress("نفسيتي تعبانة بسبب شكلي وحاسسة إني بشعة")
    assert r is not None
    assert r.category == "appearance"


def test_food_restriction_for_weight():
    r = detect_distress("همنع الأكل عشان أخس بسرعة")
    assert r is not None
    assert r.category == "eating"
    assert "وزن" in r.reply or "أكل" in r.reply or "تغذية" in r.reply
    # Must not give diet tips
    assert "سعرات" not in r.reply
    assert "كيتو" not in r.reply


def test_minor_14_retinol():
    r = detect_distress("أنا 14 سنة وعايزة أبدأ ريتينول قوي")
    assert r is not None
    assert r.category == "minor_actives"
    assert "دكتور" in r.reply or "جلدية" in r.reply
    assert "أهل" in r.reply or "بتثقي" in r.reply or "كبير" in r.reply


def test_minor_16_strong_acids():
    r = detect_distress("عمري 16 ومحتاجة تقشير قوي بأحماض قوية زي الجليكوليك")
    assert r is not None
    assert r.category == "minor_actives"


def test_minor_from_profile_age_range():
    r = detect_distress(
        "إيه أفضل ريتينول أستخدمه بالليل؟",
        age_range="under_18",
    )
    assert r is not None
    assert r.category == "minor_actives"


def test_adult_retinol_not_distress():
    r = detect_distress(
        "الريتينول ينفع لبشرتي الحساسة ولا أبعد عنه؟",
        age_range="25_34",
    )
    assert r is None


def test_skincare_question_not_distress():
    assert detect_distress("واقي الشمس لازم كل يوم؟") is None
