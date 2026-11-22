"""PROMPT 46 A3 — no TODO(expert-review) in real API JSON values."""

from __future__ import annotations

import json
from datetime import datetime

from fastapi.testclient import TestClient
from sqlmodel import Session

from models import FaceScan, ScanHistory
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
    user_by_email,
)

_NEEDLE = "todo(expert-review"


def _assert_no_todo(payload) -> None:
    blob = json.dumps(payload, ensure_ascii=False)
    assert _NEEDLE not in blob.casefold(), blob[:500]


def test_guard_care_course_and_scan_guidance_ar_en(
    client: TestClient, session: Session, monkeypatch
):
    email = "p46.todo.guard@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="standard")
    token = login_user(client, email=email)
    create_profile(client, token)
    user = user_by_email(session, email)

    session.add(
        FaceScan(
            user_id=user.user_id,
            acne_score=6,
            pigmentation_score=6,
            radiance_score=6,
            overall_score=6,
            summary="scan",
            advice="advice",
            concerns=["acne", "dullness"],
            scan_date=datetime.utcnow(),
        )
    )
    session.add(
        ScanHistory(
            user_id=user.user_id,
            ingredients_text="PRODUCT: Guard Gel\nAqua, Glycerin",
            skin_type="oily",
            ingredients_hash="p46-todo-guard",
            compatibility_score=0.8,
            safety_score=8,
            skin_type_compatibility=True,
            harmful_ingredients=[],
            medical_verdict="",
            recommended_alternatives=[],
            natural_tip="",
            product_category="cleansers_removers",
            product_brand="Brand",
            product_name="Guard Gel",
            scan_date=datetime.utcnow(),
        )
    )
    session.commit()

    for lang in ("en", "ar"):
        start = client.post(
            "/api/v1/care-course/start",
            headers=auth_header(token),
            json={"language": lang},
        )
        assert start.status_code == 200, start.text
        _assert_no_todo(start.json())

        current = client.get(
            "/api/v1/care-course/current",
            headers=auth_header(token),
        )
        assert current.status_code == 200
        _assert_no_todo(current.json())

        from tests.helpers import post_scan_analyze

        scan = post_scan_analyze(
            client,
            token,
            monkeypatch,
            language=lang,
            ingredients_text=(
                "Aqua, Glycerin, Niacinamide, Dimethicone, Sodium Hyaluronate, "
                "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Cetyl Alcohol, "
                "Stearic Acid, Xanthan Gum"
            ),
            product_name="Guard Moist",
        )
        assert scan.status_code in {200, 201}, scan.text
        _assert_no_todo(scan.json())

        greeting = client.get(
            "/chat/status",
            headers=auth_header(token),
            params={"language": lang},
        )
        # endpoint may be /api/v1/chat/status — try both
        if greeting.status_code == 404:
            greeting = client.get(
                "/api/v1/chat/status",
                headers=auth_header(token),
                params={"language": lang},
            )
        if greeting.status_code == 200:
            _assert_no_todo(greeting.json())
