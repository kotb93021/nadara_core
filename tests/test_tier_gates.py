"""Free / Standard / VIP gates on the five critical paid endpoints."""

from __future__ import annotations

from io import BytesIO

from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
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


def _scan(client, token: str):
    return client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={
            "ingredients_text": "Aqua, Glycerin, Niacinamide",
            "language": "ar",
        },
    )


def _face(client, token: str):
    return client.post(
        "/api/v1/face-scan/analyze",
        headers=auth_header(token),
        files={"image": ("face.jpg", BytesIO(b"fake-jpeg-bytes"), "image/jpeg")},
        data={"language": "ar"},
    )


def _from_products(client, token: str):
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


def test_free_product_scan_allowed(client, session):
    token = _user(client, session, "tier.free.scan@example.com", "free")
    response = _scan(client, token)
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


def test_standard_product_scan_allowed(client, session):
    token = _user(client, session, "tier.std.scan@example.com", "standard")
    assert _scan(client, token).status_code == 201


def test_standard_face_scan_allowed(client, session):
    token = _user(client, session, "tier.std.face@example.com", "standard")
    response = _face(client, token)
    assert response.status_code == 200, response.text
    assert response.json()["overall_score"] == 5


def test_standard_routine_from_products_allowed(client, session):
    token = _user(client, session, "tier.std.rfp@example.com", "standard")
    response = _from_products(client, token)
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


def test_vip_product_scan_allowed(client, session):
    token = _user(client, session, "tier.vip.scan@example.com", "vip")
    assert _scan(client, token).status_code == 201


def test_vip_face_scan_allowed(client, session):
    token = _user(client, session, "tier.vip.face@example.com", "vip")
    response = _face(client, token)
    assert response.status_code == 200, response.text


def test_vip_routine_from_products_allowed(client, session):
    token = _user(client, session, "tier.vip.rfp@example.com", "vip")
    assert _from_products(client, token).status_code == 200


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
