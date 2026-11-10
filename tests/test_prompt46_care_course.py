"""PROMPT 46 Part A — care course server source of truth (failing tests first)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lib.services.care_course_builder import (
    build_care_course,
    course_type_for_score,
    parse_overall_score,
)
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES
from models import FaceScan
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    user_by_email,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        (8.9, "care"),
        (8.95, "maintenance"),  # rounds to 9.0
        (9.0, "maintenance"),
        (9.04, "maintenance"),  # rounds to 9.0
        (9.1, "maintenance"),
        (10, "maintenance"),
        (0, "care"),
        (None, "care"),
        (8, "care"),
        (9, "maintenance"),
        ("8.9", "care"),
        ("9.0", "maintenance"),
        ("9", "maintenance"),
    ],
)
def test_course_type_score_thresholds_decimal(raw, expected):
    assert course_type_for_score(raw) == expected


def test_parse_overall_score_types():
    assert parse_overall_score(None) is None
    assert parse_overall_score(9) == Decimal("9.0")
    assert parse_overall_score(8.95) == Decimal("9.0")
    assert parse_overall_score("9.04") == Decimal("9.0")
    assert parse_overall_score("nope") is None


def test_focus_schema_category_vs_concern():
    plan = build_care_course(
        overall_score=6,
        issue_codes=["acne", "dryness"],
        skin_type="oily",
        sensitivity="low",
        course_type="care",
        language="en",
    )
    focus = plan["focus"]
    assert focus
    for item in focus:
        assert item["category"] in CANONICAL_CATEGORIES
        assert item["category"] not in {
            "acne",
            "dryness",
            "dullness",
            "pigmentation",
            "sensitivity",
        }
        assert item["concern"]
        assert item["concern"] not in CANONICAL_CATEGORIES
        assert isinstance(item["reason"], str) and item["reason"].strip()
        assert isinstance(item["look_for"], list) and len(item["look_for"]) >= 2
        assert int(item["duration_days"]) >= 7
        assert "TODO(expert-review" not in item["reason"].casefold()
        for bullet in item["look_for"]:
            assert "TODO(expert-review" not in str(bullet).casefold()
            assert "safe" not in str(bullet).casefold()
            assert "آمن" not in str(bullet)
    assert plan["weekly_outline"]
    blob = str(plan)
    assert "TODO(expert-review" not in blob.casefold()
    assert "safe" not in blob.casefold()
    assert "آمن" not in blob
    assert "علاجي" not in blob


def test_start_replaces_active_and_types_from_score(client: TestClient, session: Session):
    email = "p46.course.replace@example.com"
    register_user(client, email=email)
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
            summary="Mild congestion",
            advice="",
            concerns=["acne"],
            scan_date=datetime.utcnow(),
        )
    )
    session.commit()

    first = client.post(
        "/api/v1/care-course/start",
        headers=auth_header(token),
        json={"language": "en"},
    )
    assert first.status_code == 200, first.text
    assert first.json()["type"] == "care"
    first_id = first.json()["id"]

    # Replace (no 409)
    second = client.post(
        "/api/v1/care-course/start",
        headers=auth_header(token),
        json={"language": "en"},
    )
    assert second.status_code == 200, second.text
    assert second.json()["id"] != first_id
    assert second.json()["status"] == "active"

    current = client.get(
        "/api/v1/care-course/current",
        headers=auth_header(token),
    )
    assert current.status_code == 200
    assert current.json()["id"] == second.json()["id"]


def test_chat_context_includes_active_server_course(client: TestClient, session: Session):
    from lib.services.chat_context import ChatContextPayload, build_chat_context_block

    email = "p46.course.chat@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)
    user = user_by_email(session, email)
    session.add(
        FaceScan(
            user_id=user.user_id,
            acne_score=5,
            pigmentation_score=5,
            radiance_score=5,
            overall_score=5,
            summary="Congestion",
            advice="",
            concerns=["acne"],
            scan_date=datetime.utcnow(),
        )
    )
    session.commit()
    start = client.post(
        "/api/v1/care-course/start",
        headers=auth_header(token),
        json={"language": "en"},
    )
    assert start.status_code == 200, start.text

    block = build_chat_context_block(
        session,
        user,
        context=ChatContextPayload(type="course"),
        client_context={},
        language="en",
    )
    assert "course_type:" in block
    assert "day:" in block
    assert "focus_categories:" in block or "focus_concerns:" in block

    # Stop → omit course details
    cid = start.json()["id"]
    client.post(
        f"/api/v1/care-course/{cid}/stop",
        headers=auth_header(token),
    )
    empty = build_chat_context_block(
        session,
        user,
        context=ChatContextPayload(type="course"),
        client_context={},
        language="en",
    )
    assert "course_type: care" not in empty


def test_api_responses_have_no_todo_expert_review(client: TestClient, session: Session):
    email = "p46.course.todo@example.com"
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)
    user = user_by_email(session, email)
    session.add(
        FaceScan(
            user_id=user.user_id,
            acne_score=9,
            pigmentation_score=9,
            radiance_score=9,
            overall_score=9,
            summary="Steady",
            advice="",
            concerns=["dullness"],
            scan_date=datetime.utcnow(),
        )
    )
    session.commit()
    for lang in ("en", "ar"):
        r = client.post(
            "/api/v1/care-course/start",
            headers=auth_header(token),
            json={"language": lang},
        )
        assert r.status_code == 200, r.text
        assert "TODO(expert-review" not in r.text.casefold()
        assert r.json()["type"] == "maintenance"
