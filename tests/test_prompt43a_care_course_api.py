"""PROMPT 43A item 2 — user_course persistence + endpoints (tests first)."""

from __future__ import annotations

from datetime import datetime

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from models import FaceScan, UserCourse
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    user_by_email,
)


def _seed_face(
    session: Session,
    user_id: int,
    *,
    overall: int = 6,
    concerns: list | None = None,
) -> FaceScan:
    row = FaceScan(
        user_id=user_id,
        acne_score=overall,
        pigmentation_score=overall,
        radiance_score=overall,
        overall_score=overall,
        summary="scan",
        advice="advice",
        concerns=concerns or ["acne", "dullness"],
        scan_date=datetime.utcnow(),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def _auth_client(client: TestClient, session: Session, email: str):
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)
    user = user_by_email(session, email)
    return token, user


def test_start_current_stop_one_active(client: TestClient, session: Session):
    token, user = _auth_client(client, session, "course.a@example.com")
    face = _seed_face(session, user.user_id or 0, overall=6)

    start = client.post(
        "/api/v1/care-course/start",
        headers=auth_header(token),
        json={"course_type": "care", "language": "en"},
    )
    assert start.status_code == 200, start.text
    body = start.json()
    assert body["type"] == "care"
    assert body["status"] == "active"
    assert body["linked_face_scan_id"] == face.face_scan_id
    assert 4 <= body["duration_weeks"] <= 12
    assert 1 <= len(body["focus"]) <= 4
    course_id = body["id"]

    # PROMPT 46: second start replaces the active course
    again = client.post(
        "/api/v1/care-course/start",
        headers=auth_header(token),
        json={"course_type": "care", "language": "en"},
    )
    assert again.status_code == 200, again.text
    assert again.json()["id"] != course_id
    course_id = again.json()["id"]

    current = client.get(
        "/api/v1/care-course/current",
        headers=auth_header(token),
    )
    assert current.status_code == 200
    assert current.json()["id"] == course_id
    assert current.json()["status"] == "active"

    stop = client.post(
        f"/api/v1/care-course/{course_id}/stop",
        headers=auth_header(token),
    )
    assert stop.status_code == 200
    assert stop.json()["status"] == "stopped"

    empty = client.get(
        "/api/v1/care-course/current",
        headers=auth_header(token),
    )
    assert empty.status_code == 200
    assert empty.json() is None or empty.json().get("status") != "active"


def test_complete_and_high_score_types(client: TestClient, session: Session):
    token, user = _auth_client(client, session, "course.b@example.com")
    _seed_face(session, user.user_id or 0, overall=9, concerns=["dullness"])

    bad = client.post(
        "/api/v1/care-course/start",
        headers=auth_header(token),
        json={"course_type": "care", "language": "en"},
    )
    assert bad.status_code == 400

    start = client.post(
        "/api/v1/care-course/start",
        headers=auth_header(token),
        json={"course_type": "maintenance", "language": "en"},
    )
    assert start.status_code == 200, start.text
    assert start.json()["type"] == "maintenance"
    assert 8 <= start.json()["duration_weeks"] <= 12
    cid = start.json()["id"]

    done = client.post(
        f"/api/v1/care-course/{cid}/complete",
        headers=auth_header(token),
    )
    assert done.status_code == 200
    assert done.json()["status"] == "completed"


def test_ownership_checked(client: TestClient, session: Session):
    token_a, user_a = _auth_client(client, session, "course.owner@example.com")
    token_b, _user_b = _auth_client(client, session, "course.other@example.com")
    _seed_face(session, user_a.user_id or 0, overall=5)
    start = client.post(
        "/api/v1/care-course/start",
        headers=auth_header(token_a),
        json={"course_type": "care", "language": "en"},
    )
    assert start.status_code == 200
    cid = start.json()["id"]

    stolen = client.post(
        f"/api/v1/care-course/{cid}/stop",
        headers=auth_header(token_b),
    )
    assert stolen.status_code in {403, 404}

    # Row still active for owner
    row = session.get(UserCourse, cid)
    assert row is not None
    assert row.status == "active"
    assert row.user_id == user_a.user_id


def test_start_requires_face_scan(client: TestClient, session: Session):
    token, _user = _auth_client(client, session, "course.noface@example.com")
    resp = client.post(
        "/api/v1/care-course/start",
        headers=auth_header(token),
        json={"course_type": "care", "language": "en"},
    )
    assert resp.status_code == 404


def test_usercourse_table_fields(session: Session):
    """Model shape matches prompt contract."""
    cols = set(UserCourse.model_fields.keys())
    for required in {
        "id",
        "user_id",
        "type",
        "start_at",
        "duration_weeks",
        "focus",
        "status",
        "linked_face_scan_id",
    }:
        assert required in cols
