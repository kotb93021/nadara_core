"""PROMPT 41B — Brand+name titles, Unnamed <category> fallback, never ingredients."""

from __future__ import annotations

from types import SimpleNamespace

from lib.services.scan_display import (
    build_display_name,
    scan_identity_fields,
    unnamed_product_label,
)
from main import _history_item_from_scan, _save_scan_result
from models import ScanHistory, User
from sqlmodel import Session, select
from tests.helpers import auth_header, create_profile, login_user, register_user


def test_brand_and_name_title():
    assert (
        build_display_name(
            brand="CeraVe",
            product_name="Hydrating Cleanser",
            category="cleanser",
            language="en",
        )
        == "CeraVe Hydrating Cleanser"
    )


def test_unnamed_category_fallback_en_ar():
    assert unnamed_product_label("cleanser", "en") == "Unnamed cleanser"
    assert "غسول" in unnamed_product_label("cleanser", "ar")
    assert "بدون اسم" in unnamed_product_label("cleanser", "ar")


def test_never_uses_ingredient_as_title():
    title = build_display_name(
        brand="",
        product_name="",
        category="moisturizer",
        ingredients_text="Niacinamide, Aqua, Glycerin",
        language="en",
    )
    assert title == "Unnamed moisturizer"
    assert "Niacinamide" not in title
    assert "Aqua" not in title


def test_old_row_product_brand_headers():
    text = "PRODUCT: Soft Cream\nBRAND: La Roche\nAqua, Glycerin"
    title = build_display_name(
        brand="",
        product_name="",
        category="unknown",
        ingredients_text=text,
        language="en",
    )
    assert title == "La Roche Soft Cream"


def test_old_row_keyword_category_when_no_name():
    fields = scan_identity_fields(
        SimpleNamespace(
            product_brand="",
            product_name="",
            custom_display_name="",
            product_category=None,
            ingredients_text="Water, Glycerin, SPF 50 sunscreen filters",
        ),
        language="en",
    )
    assert fields["category"] == "sun_care"
    assert fields["display_name"] == "Unnamed sunscreen"
    assert fields["product_label"] == fields["display_name"]


def test_custom_display_name_wins():
    assert (
        build_display_name(
            brand="X",
            product_name="Y",
            custom_display_name="My bottle",
            category="serum",
            language="en",
        )
        == "My bottle"
    )


def test_history_item_never_falls_back_to_ingredient(client, session: Session):
    email = "p41b.hist@example.com"
    register_user(client, email=email)
    create_profile(client, login_user(client, email=email))
    user = session.exec(select(User).where(User.email == email)).first()
    assert user is not None
    scan = _save_scan_result(
        session,
        user_id=user.user_id,
        ingredients_text="Niacinamide, Aqua, Glycerin",
        skin_type="oily",
        ingredients_hash="prompt41b-ing-1",
        analysis={
            "safety_score": 8,
            "skin_type_compatibility": True,
            "harmful_ingredients": [],
            "medical_verdict": "ok",
            "natural_tip": "",
            "product_category": "serums_treatments",
        },
    )
    item = _history_item_from_scan(scan, language="en")
    assert item.display_name == "Unnamed serum"
    assert item.category == "serums_treatments"
    assert "Niacinamide" not in item.product_label


def test_rename_ownership(client, session: Session):
    email_a = "p41b.owner@example.com"
    email_b = "p41b.other@example.com"
    register_user(client, email=email_a)
    register_user(client, email=email_b)
    create_profile(client, login_user(client, email=email_a))
    token_a = login_user(client, email=email_a)
    token_b = login_user(client, email=email_b)

    user_a = session.exec(select(User).where(User.email == email_a)).first()
    assert user_a is not None
    scan = _save_scan_result(
        session,
        user_id=user_a.user_id,
        ingredients_text="Aqua",
        skin_type="normal",
        ingredients_hash="prompt41b-rename-1",
        analysis={
            "safety_score": 9,
            "skin_type_compatibility": True,
            "harmful_ingredients": [],
            "medical_verdict": "ok",
            "natural_tip": "",
            "product_category": "cleanser",
        },
        detected_brand="CeraVe",
        detected_product_name="Foaming Cleanser",
    )

    denied = client.patch(
        f"/scan/history/{scan.scan_id}",
        headers=auth_header(token_b),
        json={"display_name": "Stolen name"},
    )
    assert denied.status_code == 404

    ok = client.patch(
        f"/scan/history/{scan.scan_id}",
        headers=auth_header(token_a),
        json={"display_name": "Bathroom cleanser"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["display_name"] == "Bathroom cleanser"
    assert body["product_label"] == "Bathroom cleanser"
