"""PROMPT 50D — /scan/analyze never treats an ungrounded web_search as verified."""

from __future__ import annotations

from sqlmodel import Session

from database import engine
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
)


def _ready(client, email: str) -> str:
    register_user(client, email=email, password="Test1234!")
    token = login_user(client, email=email, password="Test1234!")
    create_profile(client, token)
    with Session(engine) as s:
        set_tier(s, email=email, tier="vip", days=30)
    return token


def test_web_search_without_grounding_host_is_unverified(client, monkeypatch):
    class _Front:
        product_name = "Hydro Boost Water Gel"
        brand = "Neutrogena"
        ingredients_text = ""
        image_unclear = False

    class _Lookup:
        ingredients_text = (
            "Aqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, "
            "Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, "
            "Stearic Acid, Xanthan Gum"
        )
        product_name = "Hydro Boost Water Gel"
        brand = "Neutrogena"
        source = "web_search"
        source_label = "Web"
        # Model-supplied URL only — no grounding chunk host.
        source_url = "https://www.sephora.com/product/hydro-boost"
        grounding_host = ""

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _Front()
    )
    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        lambda *_a, **_k: _Lookup(),
    )

    token = _ready(client, "p50d.webhonesty@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("front.jpg", b"\xff\xd8\xfffake", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    assert body.get("verification") == "unverified"
    assert "grounding_host" not in body
    assert "ingredients_source" not in body
    assert isinstance(body.get("safety_score"), int)
    assert isinstance(body.get("compatibility_score"), (int, float))
