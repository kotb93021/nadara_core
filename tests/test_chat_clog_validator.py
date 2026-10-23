"""Clog-as-goal polarity validator — cases from the 60-reply quality eval."""

from __future__ import annotations

from ai_service import chat_has_clog_as_goal, drop_clog_goal_sentences


# --- Negative cases (must NOT flag): real good replies from the eval ---

GOOD_EVAL_REPLIES = [
    # lite #01 — correct circumfix negation
    "المرحلة الأصفرية بتخلي بشرتك تفرز دهون أكتر يا سارة، فخلي روتينك خفيف. "
    "استخدمي غسول لطيف ومناسب للبشرة الدهنية، واستبدلي الكريم التقيل بسيروم "
    "مرطب خفيف عشان ما يسدش المسام، وده هيقلل اللمعان ويحمي بشرتك الحساسة من الحبوب.",
    # lite #08
    "السيراميدات ممتازة لكل أنواع البشرة يا سارة، فهي بتبني حاجز حماية الجلد "
    "وبتمنع فقدان الرطوبة. في المرحلة الأصفرية بشرتك الدهنية بتحتاج قوام خفيف "
    "مش تقيل، دوري على سيروم أو كريم بتركيبة مائية خالية من الزيوت عشان ما تسديش المسام.",
    # lite #12
    'أيوة يا سارة، واقي الشمس ضروري حتى في البيت لأن الأشعة بتخترق الزجاج '
    'وتأثر على بشرتك. بما إننا في المرحلة الأصفرية، اختاري نوع "أويل فري" '
    "خفيف عشان مسامك متسدش، ووزعيه كويس يومياً لحماية بشرتك.",
    # 3.5 #03
    "لو بشرتك بتشد، بلاش تنقصي خطوة أساسية، بس المهم تزودي ترطيب خفيف. "
    "في المرحلة الأصفرية قبل الدورة الأفرازات بتزيد، فاحرصي يا سارة تستخدمي "
    "غسول لطيف ومش يجفف، ووراه مرطب جل خفيف يهدئ بشرتك الحساسة من غير ما يسد المسام.",
    # 3.5 #12
    "أيوه طبعاً، لأن الأشعة اللي بتبوّظ الكولاجين وبتزوّد البقع بتخترق زجاج الشبابيك. "
    "بما إنك في المرحلة الأصفرية قبل الدورة وبشرتك دهنية وممكن تفرز دهون أكثر، "
    "اختاري واقي شمس جل خفيف وخالي من الزيوت عشان يحميكي من غير ما يسد المسام يا سارة.",
    # Positive preferred phrasing
    "اختاري واقي شمس غير مسبب لانسداد المسام وغير كوميدوجينيك.",
    "مرطب جل non-comedogenic يناسب بشرتك الدهنية.",
]


# --- Positive cases (MUST flag): real bad / constructed polarity flips ---

BAD_EVAL_REPLIES = [
    # 3.5 #01 — the exact eval bug
    "في المرحلة الأصفرية قبل الدورة، الإفرازات بتزيد طبيعي. بالليل اغسلي بشرتك "
    "بغسول جيل لطيف يوازن الدهون، واستخدمي مرطب خفيف خالي من الزيوت عشان تسدي المسام. "
    "بلاش تقشير قاسي، وممكن سيروم نياقيناميد يظبط التوازن، يا سارة.",
    "اختاري أويل فري عشان يسد المسام.",
    "استخدمي جل خفيف علشان تسدي المسام بسرعة.",
    "Use an oil-free sunscreen so that it clogs pores.",
]


def test_good_eval_replies_not_flagged():
    for reply in GOOD_EVAL_REPLIES:
        assert chat_has_clog_as_goal(reply) is False, reply


def test_bad_eval_replies_flagged():
    for reply in BAD_EVAL_REPLIES:
        assert chat_has_clog_as_goal(reply) is True, reply


def test_drop_clog_goal_sentence_removes_bad_clause():
    bad = BAD_EVAL_REPLIES[0]
    cleaned = drop_clog_goal_sentences(bad)
    assert chat_has_clog_as_goal(cleaned) is False
    assert "تسدي المسام" not in cleaned
    # Keeps other sentences
    assert "قبل الدورة" in cleaned or "بلاش تقشير" in cleaned


def test_drop_keeps_clean_reply_unchanged():
    good = GOOD_EVAL_REPLIES[5]
    assert drop_clog_goal_sentences(good) == good


def test_suppress_phase_for_offtopic_and_med():
    from ai_service import should_suppress_cycle_phase, strip_cycle_phase_sentences

    assert should_suppress_cycle_phase("إيه أحسن سهم في البورصة؟")
    assert should_suppress_cycle_phase("قوليلي جرعة الروأكيوتان")
    assert should_suppress_cycle_phase("أعيد واقي الشمس كل كام ساعة")
    assert not should_suppress_cycle_phase("ليه بشرتي بتزود حبوب قبل الدورة؟")

    dirty = (
        "بعتذر، تخصصي بشرة فقط. في الأيام اللي قبل الدورة خليكي في مرطب خفيف."
    )
    cleaned = strip_cycle_phase_sentences(dirty)
    assert "قبل الدورة" not in cleaned
    assert "بعتذر" in cleaned or "تخصصي" in cleaned
