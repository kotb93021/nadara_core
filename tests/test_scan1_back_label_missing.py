"""SCAN-1 PATCH — photograph-only path; 2 failed back-label attempts → missing.

Omar: no manual ingredient entry. Flow: needs_back_label → retake hint →
after 2 failed attempts, final honest no-verdict message + missing_products.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
)

ROOT = Path(__file__).resolve().parents[1]


def test_no_manual_ingredient_endpoint_exists(client, session):
    """There is no type/paste endpoint for ingredients."""
    email = "scan1.no.manual@example.com"
    register_user(client, email=email, full_name="No Manual")
    set_tier(session, email=email, tier="vip")
    token = login_user(client, email=email)
    create_profile(client, token)
    for path in (
        "/scan/manual",
        "/scan/ingredients/manual",
        "/api/v1/scan/manual",
        "/scan/analyze-text",
        "/scan/ingredients/paste",
    ):
        r = client.post(
            path,
            headers=auth_header(token),
            json={"ingredients_text": "Aqua, Glycerin"},
        )
        assert r.status_code in {404, 405}, f"{path} should not exist: {r.status_code}"


def test_analyze_rejects_ingredients_text_without_photo(client, session):
    """Photograph-only: Form ingredients_text alone must not produce a verdict."""
    email = "scan1.no.text@example.com"
    register_user(client, email=email, full_name="No Text")
    set_tier(session, email=email, tier="vip")
    token = login_user(client, email=email)
    create_profile(client, token)
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={
            "language": "en",
            "ingredients_text": (
                "Aqua, Glycerin, Ceramide NP, Dimethicone, Sodium Hyaluronate, "
                "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
                "Cetyl Alcohol, Stearic Acid, Xanthan Gum"
            ),
        },
    )
    # Must not succeed as a scored report via typed/pasted ingredients.
    assert r.status_code >= 400, r.text
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    assert int(body.get("safety_score") or 0) == 0


def test_unclear_label_returns_needs_better_photo(client, session, monkeypatch):
    from types import SimpleNamespace

    import main as main_mod

    email = "scan1.back.label@example.com"
    register_user(client, email=email, full_name="Back Label")
    set_tier(session, email=email, tier="vip")
    token = login_user(client, email=email)
    create_profile(client, token)

    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: SimpleNamespace(
            ingredients_text="",
            product_name="",
            brand="",
            image_unclear=True,
        ),
    )
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "en"},
        files={"image": ("x.jpg", b"fake-bytes", "image/jpeg")},
    )
    assert r.status_code == 400, r.text
    body = r.json()
    # FINISH-2: empty/unreadable OCR restores origin/main needs_better_photo.
    assert body.get("code") == "needs_better_photo"


def test_record_missing_product_after_exhausted_retakes(client, session):
    """After 2 failed back-label attempts the client records the product."""
    from sqlmodel import select

    from models import MissingProduct

    email = "scan1.missing@example.com"
    register_user(client, email=email, full_name="Missing Prod")
    set_tier(session, email=email, tier="vip")
    token = login_user(client, email=email)
    create_profile(client, token)

    r = client.post(
        "/scan/missing-products",
        headers=auth_header(token),
        json={
            "product_name": "Mystery Cream",
            "brand": "Acme",
            "reason": "back_label_unreadable",
            "failed_attempts": 2,
        },
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    assert body.get("recorded") is True
    rows = list(session.exec(select(MissingProduct)).all())
    assert any(
        (getattr(row, "product_name", None) or "") == "Mystery Cream" for row in rows
    )


def test_no_manual_source_type_in_codebase():
    """No manual source_type / private-until-confirmed layer remains."""
    banned = (
        "source_type=manual",
        'source_type": "manual"',
        "private_until_confirmed",
        "private-until-confirmed",
        "manual_ingredient_entry",
    )
    hits: list[str] = []
    for path in [
        ROOT / "main.py",
        *sorted((ROOT / "lib" / "services").glob("*.py")),
        *sorted((ROOT / "tests").glob("test_scan1*.py")),
    ]:
        if path.name.startswith("test_scan1_back_label"):
            continue  # this file may mention the ban list
        text = path.read_text(encoding="utf-8-sig", errors="ignore")
        for needle in banned:
            if needle in text:
                hits.append(f"{path.name}: {needle}")
    assert hits == [], hits
