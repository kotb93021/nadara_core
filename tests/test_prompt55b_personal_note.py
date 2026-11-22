"""PROMPT 55B — personal_note templates, validation, mode rules, API wiring."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

import pytest

from lib.services.personal_note import (
    PERSONAL_NOTE_MAX_LEN,
    build_personal_note,
    fallback_personal_note,
    personal_note_for_scan,
    validate_personal_note,
)
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    post_scan_analyze,
    register_user,
    set_tier,
    user_by_email,
)

PASSED_AR = (
    "بشرتك ليها طبيعتها الخاصة، فبنقيس كل منتج عليكي إنتي مش على حد تاني. "
    "المنتج ده عدّى الفحص حسب اللي حددتيه. "
    "جرّبيه على جزء صغير الأول وراقبي بشرتك كام يوم."
)
PASSED_EN = (
    "Your skin is one of a kind, so we check every product against you, not "
    "anyone else. This one passed the check based on what you told us. "
    "Try it on a small area first and watch how your skin feels for a few days."
)
TRIGGER_AR = (
    "بشرتك ليها طبيعتها الخاصة، وإنتي قلتي لنا إن {ingredient} بيضايقها. "
    "المنتج ده فيه {ingredient}، فمش متوافق مع بشرتك. "
    "دوّري على بديل من غيره."
)
TRIGGER_EN = (
    "Your skin is one of a kind, and you told us {ingredient} bothers it. "
    "This product contains {ingredient}, so it isn't a match for your skin. "
    "Look for an alternative without it."
)
OTHER_AR = (
    "بشرتك ليها طبيعتها الخاصة، ومش كل منتج بيناسبها. "
    "المنتج ده فيه {ingredient}، فمش متوافق مع بشرتك حسب فحصنا. "
    "دوّري على بديل بتركيبة أبسط."
)
OTHER_EN = (
    "Your skin is one of a kind and not every product suits it. "
    "This one contains {ingredient}, so it isn't a match for your skin based "
    "on our check. Look for an alternative with a simpler formula."
)


# --- exact fallbacks ------------------------------------------------------------


def test_fallback_passed_exact():
    assert fallback_personal_note(lang="ar", passed=True) == PASSED_AR
    assert fallback_personal_note(lang="en", passed=True) == PASSED_EN


def test_fallback_red_personal_trigger_exact():
    assert (
        fallback_personal_note(
            lang="ar", passed=False, ingredient="Parfum", personal_trigger=True
        )
        == TRIGGER_AR.format(ingredient="Parfum")
    )
    assert (
        fallback_personal_note(
            lang="en", passed=False, ingredient="Parfum", personal_trigger=True
        )
        == TRIGGER_EN.format(ingredient="Parfum")
    )


def test_fallback_red_other_flag_exact():
    assert (
        fallback_personal_note(
            lang="ar", passed=False, ingredient="Alcohol Denat", personal_trigger=False
        )
        == OTHER_AR.format(ingredient="Alcohol Denat")
    )
    assert (
        fallback_personal_note(
            lang="en", passed=False, ingredient="Alcohol Denat", personal_trigger=False
        )
        == OTHER_EN.format(ingredient="Alcohol Denat")
    )


def test_fallback_red_without_named_ingredient_has_no_placeholder():
    for lang in ("ar", "en"):
        note = fallback_personal_note(lang=lang, passed=False, ingredient="")
        assert "{" not in note and "}" not in note
        assert validate_personal_note(note, lang=lang, mode="none", triggers=[])


@pytest.mark.parametrize("lang", ["ar", "en"])
def test_every_fallback_is_valid_and_within_cap(lang):
    cases = [
        (fallback_personal_note(lang=lang, passed=True), "none", []),
        (fallback_personal_note(lang=lang, passed=True), "all", []),
        (fallback_personal_note(lang=lang, passed=True), "specific", ["fragrance"]),
        (
            fallback_personal_note(
                lang=lang, passed=False, ingredient="Alcohol Denat"
            ),
            "none",
            [],
        ),
        (
            fallback_personal_note(
                lang=lang,
                passed=False,
                ingredient="Parfum",
                personal_trigger=True,
            ),
            "specific",
            ["fragrance"],
        ),
    ]
    for text, mode, triggers in cases:
        assert len(text) <= PERSONAL_NOTE_MAX_LEN, text
        assert validate_personal_note(text, lang=lang, mode=mode, triggers=triggers), text


def test_long_ingredient_name_keeps_fallback_under_cap():
    name = "Some Very Long Ingredient Name " * 10
    for lang in ("ar", "en"):
        note = fallback_personal_note(
            lang=lang, passed=False, ingredient=name, personal_trigger=True
        )
        assert len(note) <= PERSONAL_NOTE_MAX_LEN


def test_max_len_constant():
    assert PERSONAL_NOTE_MAX_LEN == 280


# --- banned words / length / labels ------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "This product is safe for you.",
        "Looks safe to try.",
        "It is unsafe for your skin.",
        "المنتج ده آمن عليكي.",
        "المنتج آمنة جدًا.",
        "As a pharmacist I suggest this.",
        "Ask your doctor first.",
        "A dermatologist would like it.",
        "أنا صيدلانية وبنصحك بيه.",
        "الدكتورة قالت كده.",
        "Clinically proven to suit you.",
    ],
)
def test_banned_words_fail_validation(text):
    for mode in ("none", "all", "specific"):
        assert not validate_personal_note(
            text, lang="en", mode=mode, triggers=["fragrance"]
        ), (mode, text)


def test_length_cap():
    ok = "a" * PERSONAL_NOTE_MAX_LEN
    assert validate_personal_note(ok, lang="en", mode="none", triggers=[])
    assert not validate_personal_note(
        "a" * (PERSONAL_NOTE_MAX_LEN + 1), lang="en", mode="none", triggers=[]
    )
    assert not validate_personal_note("   ", lang="en", mode="none", triggers=[])


@pytest.mark.parametrize(
    "text",
    [
        "Great for oily skin.",
        "Your dry skin will like it.",
        "Good for combination skin types.",
        "This is for normal skin.",
        "مناسب للبشرة الدهنية.",
        "بشرتك الجافة هتحبه.",
        "للبشرة المختلطة والعادية.",
    ],
)
def test_skin_type_labels_fail_validation(text):
    assert not validate_personal_note(text, lang="en", mode="none", triggers=[])


# --- mode rules ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Because of your sensitivity, skip this one.",
        "Your sensitive nature matters here.",
        "You told us fragrance bothers your skin.",
        "عشان حساسية بشرتك مش متوافق.",
        "إنتي قلتي لنا إن العطور بتضايق بشرتك.",
        "One of your triggers is in here.",
    ],
)
def test_mode_none_never_mentions_sensitivity_or_triggers(text):
    assert not validate_personal_note(text, lang="en", mode="none", triggers=[])


def test_mode_none_candidate_falls_back_to_fallback():
    note = build_personal_note(
        lang="en",
        mode="none",
        triggers=[],
        safety_score=4,
        skin_ok=False,
        harmful=[{"name": "Alcohol Denat", "reason": "drying"}],
        personal_trigger_matches=[],
        candidate="Because of your sensitivity this is a no.",
    )
    assert note == OTHER_EN.format(ingredient="Alcohol Denat")


def test_mode_none_ignores_stray_trigger_matches():
    note = build_personal_note(
        lang="en",
        mode="none",
        triggers=[],
        safety_score=4,
        skin_ok=False,
        harmful=[{"name": "Parfum", "reason": "x"}],
        personal_trigger_matches=[{"code": "fragrance", "ingredient": "Parfum"}],
    )
    assert "you told us" not in note.casefold()
    assert note == OTHER_EN.format(ingredient="Parfum")


def test_specific_may_name_only_her_groups():
    mine = ["fragrance"]
    assert validate_personal_note(
        "You told us fragrance bothers your skin, so this isn't a match for your skin.",
        lang="en",
        mode="specific",
        triggers=mine,
    )
    assert validate_personal_note(
        "إنتي قلتي لنا إن العطور بتضايق بشرتك، فمش متوافق مع بشرتك.",
        lang="ar",
        mode="specific",
        triggers=mine,
    )
    for other in (
        "This has retinol in it.",
        "Vitamin C is in this formula.",
        "It has essential oils.",
        "It contains exfoliating acids.",
        "فيه زيوت عطرية.",
        "فيه ريتينول.",
    ):
        assert not validate_personal_note(
            other, lang="en", mode="specific", triggers=mine
        ), other


def test_specific_red_with_personal_trigger_uses_trigger_template():
    note = build_personal_note(
        lang="en",
        mode="specific",
        triggers=["fragrance"],
        safety_score=6,
        skin_ok=False,
        harmful=[{"name": "Parfum", "reason": "x"}],
        personal_trigger_matches=[{"code": "fragrance", "ingredient": "Parfum"}],
    )
    assert note == TRIGGER_EN.format(ingredient="Parfum")
    note_ar = build_personal_note(
        lang="ar",
        mode="specific",
        triggers=["fragrance"],
        safety_score=6,
        skin_ok=False,
        harmful=[{"name": "Parfum", "reason": "x"}],
        personal_trigger_matches=[{"code": "fragrance", "ingredient": "Parfum"}],
    )
    assert note_ar == TRIGGER_AR.format(ingredient="Parfum")


def test_specific_unselected_group_candidate_rejected():
    note = build_personal_note(
        lang="en",
        mode="specific",
        triggers=["fragrance"],
        safety_score=8,
        skin_ok=True,
        harmful=[],
        personal_trigger_matches=[],
        candidate="Watch out, retinol can be strong.",
    )
    # 55E — mode-specific green names her unmatched trigger groups (plain words).
    assert "fragrance" in note.lower()
    assert "retinol" not in note.lower()
    assert validate_personal_note(
        note, lang="en", mode="specific", triggers=["fragrance"]
    )


def test_mode_all_allows_gentle_care_but_not_her_triggers_wording():
    assert validate_personal_note(
        "We keep an extra gentle eye on every flagged ingredient for you.",
        lang="en",
        mode="all",
        triggers=[],
    )
    assert not validate_personal_note(
        "You told us fragrance bothers your skin.",
        lang="en",
        mode="all",
        triggers=[],
    )


# --- build: pass rule + candidate -----------------------------------------------------


def test_build_passed_uses_single_pass_rule():
    base = dict(lang="en", mode="none", triggers=[], harmful=[], personal_trigger_matches=[])
    assert (
        build_personal_note(safety_score=7, skin_ok=True, **base) == PASSED_EN
    )
    # Below the pass line / skin mismatch is NOT passed even without flags.
    assert build_personal_note(safety_score=6, skin_ok=True, **base) != PASSED_EN
    assert build_personal_note(safety_score=9, skin_ok=False, **base) != PASSED_EN


def test_build_valid_candidate_is_used():
    cand = "A short, kind note that names nothing special."
    assert (
        build_personal_note(
            lang="en",
            mode="none",
            triggers=[],
            safety_score=8,
            skin_ok=True,
            harmful=[],
            personal_trigger_matches=[],
            candidate=cand,
        )
        == cand
    )


def test_build_invalid_candidate_falls_back():
    note = build_personal_note(
        lang="ar",
        mode="none",
        triggers=[],
        safety_score=8,
        skin_ok=True,
        harmful=[],
        personal_trigger_matches=[],
        candidate="المنتج ده آمن تمامًا.",
    )
    assert note == PASSED_AR


def test_personal_note_for_scan_no_verdict_is_empty():
    identity_only = SimpleNamespace(
        safety_score=0,
        skin_type_compatibility=False,
        harmful_ingredients=[],
        ingredients_text="PRODUCT: Jar\nINGREDIENTS:",
        analysis_source="identity_only",
    )
    assert personal_note_for_scan(identity_only, lang="en") == ""


def test_personal_note_for_scan_specific_matches_from_label():
    scan = SimpleNamespace(
        safety_score=8,
        skin_type_compatibility=True,
        harmful_ingredients=[],
        ingredients_text="Aqua, Glycerin, Linalool",
        analysis_source="ingredients_from_photo",
    )
    note = personal_note_for_scan(
        scan, lang="en", mode="specific", triggers=["fragrance"]
    )
    assert note == TRIGGER_EN.format(ingredient="Linalool")
    plain = personal_note_for_scan(scan, lang="en", mode="none", triggers=[])
    assert plain == PASSED_EN


# --- API ---------------------------------------------------------------------------------

_FULL_INCI = (
    "Aqua, Glycerin, Ceramide NP, Dimethicone, Sodium Hyaluronate, "
    "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
    "Cetyl Alcohol, Stearic Acid, Xanthan Gum"
)


def _ready(client, session, email):
    register_user(client, email=email, full_name="Note User")
    set_tier(session, email=email, tier="vip")
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_scan_analyze_and_history_include_personal_note(
    client, session, monkeypatch, lang
):
    token = _ready(client, session, f"p55b.note.{lang}@example.com")
    r = post_scan_analyze(
        client,
        token,
        monkeypatch,
        language=lang,
        ingredients_text=_FULL_INCI,
        product_name="Soft Cream",
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    note = body["personal_note"]
    assert note
    # create_profile uses sensitivity_level=high → mode all; 55E mode-aware green.
    if lang == "en":
        assert "passed the check" in note.lower()
        assert "extra care" in note.lower() or "irritated" in note.lower()
    else:
        assert "عدّى الفحص" in note or "عدى الفحص" in note
        assert "بعناية" in note or "بحرص" in note
    assert validate_personal_note(note, lang=lang, mode="all", triggers=[])
    # Old guidance fields are untouched.
    assert "guidance" in body and "medical_verdict" in body and "natural_tip" in body

    h = client.get("/scan/history", headers=auth_header(token))
    assert h.status_code == 200, h.text
    items = h.json()
    assert items and "personal_note" in items[0]
    assert items[0]["personal_note"]  # computed on read from stored facts
    one = client.get(f"/scan/history/{body['scan_id']}", headers=auth_header(token))
    assert one.status_code == 200
    assert one.json()["personal_note"] == items[0]["personal_note"]


def test_scan_analyze_red_names_the_flag(client, session, monkeypatch):
    token = _ready(client, session, "p55b.note.red@example.com")
    r = post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="en",
        ingredients_text=_FULL_INCI + ", Alcohol Denat",
        product_name="Soft Cream",
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    assert body["safety_score"] < 7
    assert body["personal_note"] == OTHER_EN.format(ingredient="Alcohol Denat")


def test_history_note_for_identity_only_scan_is_empty(client, session):
    from models import ScanHistory

    email = "p55b.note.idonly@example.com"
    token = _ready(client, session, email)
    user = user_by_email(session, email)
    row = ScanHistory(
        user_id=user.user_id,
        ingredients_text="PRODUCT: Mystery Jar\nBRAND: Acme\nINGREDIENTS:",
        skin_type="oily",
        ingredients_hash="p55b-identity-only",
        compatibility_score=0.0,
        safety_score=0,
        skin_type_compatibility=False,
        harmful_ingredients=[],
        medical_verdict="",
        recommended_alternatives=[],
        natural_tip="",
        scan_date=datetime.utcnow(),
    )
    row.analysis_source = "identity_only"
    session.add(row)
    session.commit()
    r = client.get("/scan/history", headers=auth_header(token))
    assert r.status_code == 200, r.text
    assert r.json()[0]["personal_note"] == ""
