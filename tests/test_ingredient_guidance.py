"""PROMPT 26 — deterministic scan guidance; no product recommendations."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import select

from ai_service import _scan_analyze_prompt
from lib.services.ingredient_guidance import (
    BANNED_BRAND_NEEDLES,
    GUIDANCE_CATEGORIES,
    build_scan_guidance,
    guidance_contains_banned_brand,
    guidance_for_category,
)
from models import ScanHistory, SkinProfile, User
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
)


def _ready(client, email: str) -> str:
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


# ---------------------------------------------------------------------------
# (a) Gemini prompt must not ask for alternatives / recommended products
# ---------------------------------------------------------------------------


def test_scan_analyze_prompt_has_no_alternatives_instruction():
    prompt = _scan_analyze_prompt(
        skin="oily",
        sensitivity="low",
        age_context="25_34",
        sensitivity_block="",
        ingredients_text="Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, Xanthan Gum",
        reason_lang="Arabic",
        brand_ban_extra=False,
    )
    lower = prompt.casefold()
    banned_phrases = (
        "alts:",
        "recommended_alternatives",
        "recommend a product",
        "recommend products",
        "recommended product",
        "best_overall",
        "best_value",
        "best_budget",
        "product_type",
        "criteria guides",
        "brand_ban",
        "cerave",
        "la roche",
        "the ordinary",
    )
    for phrase in banned_phrases:
        assert phrase not in lower, f"prompt still asks for alternatives: {phrase}"
    # Still asks for flags / score — educational analysis only.
    assert "safety_score" in lower
    assert "flags" in lower


# ---------------------------------------------------------------------------
# (b)+(c) Analyze response: empty alternatives + guidance shape
# ---------------------------------------------------------------------------


def test_scan_analyze_returns_empty_alternatives_and_guidance(client, monkeypatch):
    from tests.helpers import post_scan_analyze

    token = _ready(client, "guide.scan@example.com")
    response = post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="ar",
        ingredients_text=(
            "Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, "
            "Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, "
            "Stearic Acid, Xanthan Gum, Alcohol Denat., Fragrance, Parfum"
        ),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["recommended_alternatives"] == []
    # Legacy alias for older clients that read `alternatives`.
    assert body.get("alternatives", []) == []
    guidance = body["guidance"]
    assert isinstance(guidance, dict)
    look_for = guidance["look_for"]
    assert 3 <= len(look_for) <= 5
    for item in look_for:
        assert item["ingredient_type"].strip()
        assert item["why"].strip()
    assert isinstance(guidance["watch_out"], list)
    assert guidance["texture_tip"].strip()
    assert guidance["disclaimer"].strip()
    # Flags from THIS scan should surface in watch_out.
    watch_blob = " ".join(guidance["watch_out"]).casefold()
    assert "عطر" in watch_blob or "بارفان" in watch_blob or "fragrance" in watch_blob


def test_guidance_is_deterministic_no_model():
    a = build_scan_guidance(
        skin_type="oily",
        concerns=["acne"],
        harmful_ingredients=[{"name": "Fragrance", "reason": "irritant"}],
        language="en",
        category="moisturizers_barrier",
    )
    b = build_scan_guidance(
        skin_type="oily",
        concerns=["acne"],
        harmful_ingredients=[{"name": "Fragrance", "reason": "irritant"}],
        language="en",
        category="moisturizers_barrier",
    )
    assert a == b
    assert 3 <= len(a["look_for"]) <= 5
    assert any("fragrance" in w.casefold() for w in a["watch_out"])


# ---------------------------------------------------------------------------
# (d) Brand / product name ban across skin × concern grid
# ---------------------------------------------------------------------------


def test_guidance_grid_has_no_brand_or_product_names():
    skins = ["oily", "dry", "combination", "normal", "sensitive", "unknown", ""]
    concerns_opts = [
        [],
        ["acne"],
        ["pigmentation"],
        ["dryness"],
        ["aging"],
        ["redness"],
        ["acne", "redness"],
    ]
    flags = [
        None,
        [{"name": "Fragrance", "reason": "irritant"}],
        [{"name": "Alcohol Denat", "reason": "drying"}],
        [{"name": "Coconut Oil", "reason": "comedogenic"}],
    ]
    for skin in skins:
        for concerns in concerns_opts:
            for harmful in flags:
                for lang in ("ar", "en"):
                    for cat in GUIDANCE_CATEGORIES:
                        g = build_scan_guidance(
                            skin_type=skin or None,
                            concerns=concerns,
                            harmful_ingredients=harmful,
                            language=lang,
                            category=cat,
                        )
                        hits = guidance_contains_banned_brand(g)
                        assert not hits, (
                            f"banned {hits} in guidance skin={skin} "
                            f"concerns={concerns} cat={cat} lang={lang}: {g}"
                        )
                        # Sanity: banned list itself is non-empty.
                        assert "cerave" in BANNED_BRAND_NEEDLES


def test_guidance_for_category_export():
    g = guidance_for_category("sun_care", "dry", ["pigmentation"], language="en")
    assert g["category"] == "sun_care"
    assert 3 <= len(g["look_for"]) <= 5
    assert not guidance_contains_banned_brand(g)


# ---------------------------------------------------------------------------
# (e) Unknown / missing skin type → generic guidance, no crash
# ---------------------------------------------------------------------------


def test_unknown_skin_type_generic_guidance():
    g = build_scan_guidance(skin_type=None, concerns=None, language="ar")
    assert 3 <= len(g["look_for"]) <= 5
    assert g["texture_tip"]
    assert g["disclaimer"]
    g2 = build_scan_guidance(skin_type="???weird???", language="en")
    assert 3 <= len(g2["look_for"]) <= 5


# ---------------------------------------------------------------------------
# (f) Old ScanHistory rows with saved alternatives → [] + guidance on read
# ---------------------------------------------------------------------------


def test_history_strips_legacy_alternatives_and_computes_guidance(
    client, session
):
    email = "guide.hist@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)

    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    profile = session.exec(
        select(SkinProfile).where(SkinProfile.user_id == user.user_id)
    ).first()
    assert profile is not None
    legacy_alts = [
        {
            "category_key": "best_overall",
            "product_type": "light gel moisturizer",
            "look_for": ["niacinamide"],
            "avoid": ["fragrance"],
            "texture_price_hint": "gel — mid",
            "reason": "legacy criteria card",
            "product_name": "CeraVe PM",
            "brand": "CeraVe",
        }
    ]
    row = ScanHistory(
        user_id=user.user_id,
        ingredients_text="Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, Xanthan Gum, Alcohol Denat., Fragrance",
        skin_type=profile.skin_type,
        ingredients_hash="legacy-guide-hash",
        compatibility_score=0.5,
        safety_score=5,
        skin_type_compatibility=False,
        harmful_ingredients=[
            {"name": "Fragrance", "reason": "irritant"},
            {"name": "Alcohol Denat", "reason": "drying"},
        ],
        medical_verdict="",
        recommended_alternatives=legacy_alts,
        natural_tip="",
        scan_date=datetime.utcnow(),
    )
    session.add(row)
    session.commit()
    session.refresh(row)

    response = client.get("/scan/history", headers=auth_header(token))
    assert response.status_code == 200, response.text
    items = response.json()
    assert items, "expected at least the seeded history row"
    match = next(i for i in items if i["scan_id"] == row.scan_id)
    assert match["recommended_alternatives"] == []
    assert match.get("alternatives", []) == []
    guidance = match["guidance"]
    assert 3 <= len(guidance["look_for"]) <= 5
    watch_blob = " ".join(guidance["watch_out"]).casefold()
    assert (
        "عطر" in watch_blob
        or "بارفان" in watch_blob
        or "fragrance" in watch_blob
        or "كحول" in watch_blob
        or "alcohol" in watch_blob
    )
    # Nothing new stored — DB still has legacy alts column value untouched.
    session.refresh(row)
    assert row.recommended_alternatives == legacy_alts
