"""PROMPT 39 Part A — current /scan/analyze JSON must parse on APK v10 field casts."""

from __future__ import annotations

from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    post_scan_analyze,
    register_user,
    set_tier,
)

_FULL = (
    "Aqua, Fragrance, Glycerin, Dimethicone, Sodium Hyaluronate, "
    "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
    "Cetyl Alcohol, Stearic Acid, Xanthan Gum"
)


def _ready(client, session, email: str, *, tier: str = "free") -> str:
    register_user(client, email=email)
    if tier != "free":
        set_tier(session, email=email, tier=tier)
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


REQUIRED_SCAN_KEYS = {
    "scan_id",
    "compatibility_score",
    "safety_score",
    "skin_type_compatibility",
    "harmful_ingredients",
    "medical_verdict",
    "recommended_alternatives",
    "from_cache",
}


def test_scan_analyze_wire_shape_for_v10_casts(client, session, monkeypatch):
    token = _ready(client, session, "p39.wire@example.com")
    r = post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="en",
        ingredients_text=_FULL,
        product_name="Wire Gel",
    )
    assert r.status_code == 201, r.text
    body = r.json()
    missing = REQUIRED_SCAN_KEYS - set(body)
    assert not missing, missing
    assert isinstance(body["scan_id"], int)
    assert isinstance(body["safety_score"], int)
    assert isinstance(body["compatibility_score"], (int, float))
    assert isinstance(body["skin_type_compatibility"], bool)
    assert isinstance(body["medical_verdict"], str)
    assert isinstance(body["recommended_alternatives"], list)
    assert body["recommended_alternatives"] == []
    assert isinstance(body.get("alternatives"), list)
    assert isinstance(body["harmful_ingredients"], list)
    for row in body["harmful_ingredients"]:
        assert isinstance(row.get("name"), str)
        assert isinstance(row.get("reason"), str)
    # Guidance must be a dict with content (Part C); never omit the key.
    assert isinstance(body.get("guidance"), dict)
    g = body["guidance"]
    assert g.get("look_for") or g.get("watch_out") or g.get("texture_tip")


def test_routine_accepts_legacy_product_names_alias(client, session, monkeypatch):
    """Older clients may still POST product_names; must not 422."""
    token = _ready(
        client, session, "p39.legacy.routine@example.com", tier="vip"
    )
    post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="en",
        ingredients_text=(
            "Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, "
            "Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, "
            "Stearic Acid, Xanthan Gum"
        ),
        product_name="Moist",
    )
    r = client.post(
        "/routine/from-products",
        headers=auth_header(token),
        json={"product_names": ["Moist"], "language": "en"},
    )
    assert r.status_code == 200, r.text
