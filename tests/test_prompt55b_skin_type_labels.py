"""PROMPT 55B — neutralize_skin_type_labels + never applied to product names."""

from __future__ import annotations

import re
from datetime import datetime

import pytest

from lib.services.skin_type_labels import (
    contains_skin_type_label,
    neutralize_flag_text,
    neutralize_report_fields,
    neutralize_skin_type_labels,
)
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
    user_by_email,
)

EN_LABELLED = re.compile(
    r"\b(?:oily|dry|combination|normal|sensitive)\s+skin", re.IGNORECASE
)
AR_LABELLED = re.compile(r"البشرة\s+(?:الدهنية|الجافة|المختلطة|العادية|الحساسة)")


# --- neutralize cases ----------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Looks suitable for oily skin.", "Looks like a match for your skin."),
        ("This is suitable for dry skin.", "This is a match for your skin."),
        ("Not suitable for oily skin.", "Isn't a match for your skin."),
        (
            "This cream is not suitable for dry skin.",
            "This cream isn't a match for your skin.",
        ),
        ("Too heavy for oily skin.", "Isn't a match for your skin."),
        ("Great for combination skin.", "A match for your skin."),
        ("Oily skin may feel weighed down.", "Your skin may feel weighed down."),
        ("Can sting sensitive skin.", "Can sting your skin."),
        ("Use on normal skin daily.", "Use on your skin daily."),
        ("Made for oily and combination skin types.", "A match for your skin."),
        ("Great for people with dry skin.", "Great for your skin."),
    ],
)
def test_neutralize_english_cases(text, expected):
    out = neutralize_skin_type_labels(text, "en")
    assert out == expected
    assert not EN_LABELLED.search(out), out


def test_suitable_for_oily_skin_becomes_match_your_skin():
    out = neutralize_skin_type_labels("Looks suitable for oily skin.", "en")
    assert out == "Looks like a match for your skin."


def test_mismatch_reads_isnt_a_match_for_your_skin():
    out = neutralize_skin_type_labels("Unsuitable for dry skin.", "en")
    assert out == "Isn't a match for your skin."


@pytest.mark.parametrize(
    "text,expected",
    [
        ("مناسب للبشرة الدهنية.", "مناسب لبشرتك."),
        ("مش مناسب للبشرة الجافة", "مش مناسب لبشرتك"),
        ("البشرة المختلطة بتحبه", "بشرتك بتحبه"),
        ("للبشرة الدهنية والمختلطة", "لبشرتك"),
        ("بشرتك الحساسة هتتضايق", "بشرتك هتتضايق"),
        ("مناسب لبشرة عادية", "مناسب لبشرتك"),
        ("استخدميه على البشرة العادية", "استخدميه على بشرتك"),
    ],
)
def test_neutralize_arabic_cases(text, expected):
    out = neutralize_skin_type_labels(text, "ar")
    assert out == expected
    assert not AR_LABELLED.search(out)


def test_text_without_labels_is_unchanged():
    for text, lang in (
        ("This has fragrance in it.", "en"),
        ("Your skin is one of a kind.", "en"),
        ("المنتج ده فيه عطور.", "ar"),
        ("Apply to dry patches only.", "en"),  # no "skin" label
        ("", "en"),
    ):
        assert neutralize_skin_type_labels(text, lang) == text


def test_contains_skin_type_label_detects_both_languages():
    assert contains_skin_type_label("great for oily skin")
    assert contains_skin_type_label("للبشرة الدهنية")
    assert not contains_skin_type_label("a match for your skin")
    assert not contains_skin_type_label("بشرتك ليها طبيعتها الخاصة")


# --- product names are never processed -------------------------------------------

PRODUCT = "CeraVe Foaming Cleanser for Oily Skin"


def test_neutralize_is_report_prose_only_documented_on_names():
    """The function itself rewrites any string — so callers must never pass names.

    ``neutralize_report_fields`` is the only entry point used on responses and it
    never touches identity fields.
    """
    assert neutralize_skin_type_labels(PRODUCT, "en") != PRODUCT  # why we never call it
    payload = {
        "product_name": PRODUCT,
        "brand": "CeraVe",
        "display_name": PRODUCT,
        "detected_product_name": PRODUCT,
        "product_label": PRODUCT,
        "medical_verdict": "Looks suitable for oily skin.",
        "natural_tip": "Great for dry skin.",
        "personal_note": "Fine for oily skin.",
        "harmful_ingredients": [
            {"name": "Oily Skin Extract", "reason": "can sting sensitive skin"}
        ],
    }
    out = neutralize_report_fields(payload, "en")
    for key in ("product_name", "brand", "display_name", "detected_product_name", "product_label"):
        assert out[key] == payload[key], key
    assert out["harmful_ingredients"][0]["name"] == "Oily Skin Extract"
    assert out["harmful_ingredients"][0]["reason"] == "can sting your skin"
    assert not EN_LABELLED.search(out["medical_verdict"])
    assert not EN_LABELLED.search(out["natural_tip"])
    assert not EN_LABELLED.search(out["personal_note"])
    # Input is not mutated.
    assert payload["medical_verdict"] == "Looks suitable for oily skin."


def test_flag_text_leaves_name_alone():
    flag = {"name": "Dry Skin Complex", "reason": "too heavy for oily skin"}
    out = neutralize_flag_text(flag, "en")
    assert out["name"] == "Dry Skin Complex"
    assert out["reason"] == "Isn't a match for your skin"


def _ready(client, session, email):
    register_user(client, email=email, full_name="Label User")
    set_tier(session, email=email, tier="vip")
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


def test_response_builder_neutralizes_prose_but_not_product_name(client, session):
    from models import ScanHistory

    email = "p55b.labels.history@example.com"
    token = _ready(client, session, email)
    user = user_by_email(session, email)
    session.add(
        ScanHistory(
            user_id=user.user_id,
            ingredients_text="PRODUCT: Foaming Cleanser for Oily Skin\nBRAND: CeraVe\nAqua, Glycerin",
            skin_type="oily",
            ingredients_hash="p55b-labels-hist",
            compatibility_score=0.8,
            safety_score=8,
            skin_type_compatibility=True,
            harmful_ingredients=[
                {"name": "Fragrance", "reason": "can sting sensitive skin"}
            ],
            medical_verdict="Looks suitable for oily skin.",
            recommended_alternatives=[],
            natural_tip="Great for dry skin.",
            product_category="cleansers_removers",
            product_brand="CeraVe",
            product_name="Foaming Cleanser for Oily Skin",
            scan_date=datetime.utcnow(),
        )
    )
    session.commit()
    r = client.get("/scan/history", headers=auth_header(token))
    assert r.status_code == 200, r.text
    item = r.json()[0]
    # Identity fields untouched.
    assert item["product_name"] == "Foaming Cleanser for Oily Skin"
    assert item["brand"] == "CeraVe"
    assert "Oily Skin" in item["display_name"] or "Oily Skin" in item["product_label"]
    # Report prose neutralized.
    assert item["medical_verdict"] == "Looks like a match for your skin."
    assert item["natural_tip"] == "A match for your skin."
    assert item["harmful_ingredients"][0]["name"] == "Fragrance"
    assert item["harmful_ingredients"][0]["reason"] == "can sting your skin"
    for key in ("medical_verdict", "natural_tip", "personal_note"):
        assert not EN_LABELLED.search(item[key]), key


def test_scan_analyze_response_neutralizes_prose_keeps_detected_name(
    client, session, monkeypatch
):
    def fake_analyze(ingredients_text="", *_a, **_k):
        return {
            "safety_score": 8,
            "skin_type_compatibility": True,
            "harmful_ingredients": [],
            "medical_verdict": "Looks suitable for oily skin.",
            "natural_tip": "Great for dry skin.",
            "product_category": "cleansers_removers",
            "recommended_alternatives": [],
        }

    monkeypatch.setattr("main.analyze_ingredients", fake_analyze)
    token = _ready(client, session, "p55b.labels.analyze@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={
            "ingredients_text": (
                f"PRODUCT: {PRODUCT}\n"
                "Aqua, Glycerin, Ceramide NP, Dimethicone, Sodium Hyaluronate, "
                "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
                "Cetyl Alcohol, Stearic Acid, Xanthan Gum"
            ),
            "language": "en",
        },
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    assert body["medical_verdict"] == "Looks like a match for your skin."
    assert body["natural_tip"] == "A match for your skin."
    assert not EN_LABELLED.search(body["personal_note"])
    # Name fields are whatever the label/OCR said — never rewritten.
    for key in ("detected_product_name", "display_name"):
        assert "your skin" not in body[key].lower(), (key, body[key])


def test_scan_prompt_forbids_skin_type_labels():
    import ai_service

    prompt = ai_service._scan_analyze_prompt(
        skin="oily",
        sensitivity="low",
        age_context="25-34",
        sensitivity_block="",
        ingredients_text="Aqua",
        reason_lang="English",
    )
    assert "NEVER use skin-type labels" in prompt
    assert "isn't a match for your skin" in prompt
    assert "مش متوافق مع بشرتك" in prompt
