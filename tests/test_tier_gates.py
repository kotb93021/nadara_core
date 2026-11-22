"""Free / Standard / VIP gates on the five critical paid endpoints."""

from __future__ import annotations

from io import BytesIO

from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    post_scan_analyze,
    register_user,
    set_tier,
)

# Top 5 endpoints under tier policy:
# 1. /scan/analyze              (product_scan)
# 2. /api/v1/face-scan/analyze  (face_scan)
# 3. /routine/from-products     (routine_from_products)
# 4. /api/v1/conflicts/check    (ingredient_conflict)
# 5. /api/v1/treatment-course/recommend (treatment_course)


def _user(client, session, email: str, tier: str) -> str:
    register_user(client, email=email)
    set_tier(session, email=email, tier=tier)
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


def _locked(response) -> bool:
    if response.status_code != 403:
        return False
    detail = response.json().get("detail")
    if isinstance(detail, dict):
        return detail.get("code") == "FEATURE_LOCKED_UPGRADE_REQUIRED"
    return "FEATURE_LOCKED" in str(detail)


def _scan(client, token: str, monkeypatch):
    return post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="ar",
        ingredients_text=(
            "Aqua, Glycerin, Niacinamide, Dimethicone, Sodium Hyaluronate, "
            "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Cetyl Alcohol, "
            "Stearic Acid, Xanthan Gum"
        ),
    )


def _face(client, token: str):
    return client.post(
        "/api/v1/face-scan/analyze",
        headers=auth_header(token),
        files={"image": ("face.jpg", BytesIO(b"fake-jpeg-bytes"), "image/jpeg")},
        data={"language": "ar"},
    )


def _from_products(client, token: str, session=None, email: str | None = None):
    # PROMPT 27A: Gemini routine needs ≥1 eligible (scan-passing) product.
    if session is not None and email:
        from models import ScanHistory, User
        from sqlmodel import select

        user = session.exec(select(User).where(User.email == email)).first()
        if user is not None:
            for label in ("CeraVe Cleanser", "The Ordinary Niacinamide"):
                session.add(
                    ScanHistory(
                        user_id=user.user_id,
                        ingredients_text=f"PRODUCT: {label}\nAqua, Glycerin",
                        skin_type="oily",
                        ingredients_hash=f"tier-{email}-{label}",
                        compatibility_score=0.8,
                        safety_score=8,
                        skin_type_compatibility=True,
                        harmful_ingredients=[],
                        medical_verdict="",
                        recommended_alternatives=[],
                        natural_tip="",
                    )
                )
            session.commit()
    return client.post(
        "/routine/from-products",
        headers=auth_header(token),
        json={"products": ["CeraVe Cleanser", "The Ordinary Niacinamide"], "language": "ar"},
    )


def _conflicts(client, token: str):
    return client.post(
        "/api/v1/conflicts/check",
        headers=auth_header(token),
        json={
            "products": [
                {"name": "Retinol Serum", "ingredients_text": "Retinol, Aqua"},
                {"name": "AHA Toner", "ingredients_text": "Glycolic Acid, Aqua"},
            ],
            "language": "ar",
        },
    )


def _treatment(client, token: str):
    return client.post(
        "/api/v1/treatment-course/recommend",
        headers=auth_header(token),
        json={
            "overall_score": 4,
            "acne_score": 3,
            "pigmentation_score": 5,
            "radiance_score": 4,
            "summary": "test",
            "concerns": ["acne"],
            "language": "ar",
        },
    )


# --- Free ---


def test_free_product_scan_allowed(client, session, monkeypatch):
    token = _user(client, session, "tier.free.scan@example.com", "free")
    response = _scan(client, token, monkeypatch)
    assert response.status_code == 201, response.text


def test_free_face_scan_locked(client, session):
    token = _user(client, session, "tier.free.face@example.com", "free")
    assert _locked(_face(client, token))


def test_free_routine_from_products_locked(client, session):
    token = _user(client, session, "tier.free.rfp@example.com", "free")
    assert _locked(_from_products(client, token))


def test_free_conflicts_allowed_basic(client, session):
    token = _user(client, session, "tier.free.conflicts@example.com", "free")
    response = _conflicts(client, token)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["is_vip"] is False
    assert body["conflicts"] == []
    assert body.get("conflicts_basic") is not None


def test_free_treatment_locked(client, session):
    token = _user(client, session, "tier.free.treat@example.com", "free")
    assert _locked(_treatment(client, token))


# --- Standard ---


def test_standard_product_scan_allowed(client, session, monkeypatch):
    token = _user(client, session, "tier.std.scan@example.com", "standard")
    assert _scan(client, token, monkeypatch).status_code == 201


def test_standard_face_scan_allowed(client, session):
    token = _user(client, session, "tier.std.face@example.com", "standard")
    response = _face(client, token)
    assert response.status_code == 200, response.text
    assert response.json()["overall_score"] == 5


def test_standard_routine_from_products_allowed(client, session):
    email = "tier.std.rfp@example.com"
    token = _user(client, session, email, "standard")
    response = _from_products(client, token, session=session, email=email)
    assert response.status_code == 200, response.text
    assert len(response.json()["morning_steps"]) >= 1


def test_standard_conflicts_allowed_basic(client, session):
    token = _user(client, session, "tier.std.conflicts@example.com", "standard")
    response = _conflicts(client, token)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["is_vip"] is False
    assert body["conflicts"] == []


def test_standard_treatment_locked(client, session):
    token = _user(client, session, "tier.std.treat@example.com", "standard")
    assert _locked(_treatment(client, token))


# --- VIP ---


def test_vip_product_scan_allowed(client, session, monkeypatch):
    token = _user(client, session, "tier.vip.scan@example.com", "vip")
    assert _scan(client, token, monkeypatch).status_code == 201


def test_vip_face_scan_allowed(client, session):
    token = _user(client, session, "tier.vip.face@example.com", "vip")
    response = _face(client, token)
    assert response.status_code == 200, response.text


def test_vip_routine_from_products_allowed(client, session):
    email = "tier.vip.rfp@example.com"
    token = _user(client, session, email, "vip")
    assert _from_products(client, token, session=session, email=email).status_code == 200


def test_vip_conflicts_allowed(client, session):
    token = _user(client, session, "tier.vip.conflicts@example.com", "vip")
    response = _conflicts(client, token)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["is_vip"] is True
    # Conftest stubs check_products → []; shape still VIP (full list field).
    assert "conflicts" in body


def test_vip_treatment_allowed(client, session):
    token = _user(client, session, "tier.vip.treat@example.com", "vip")
    response = _treatment(client, token)
    assert response.status_code == 200, response.text
    assert len(response.json()["products"]) >= 1
