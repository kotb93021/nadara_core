"""PROMPT 43A item 3 — chat `course` context grounding."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import Session

from lib.services.chat_context import (
    CONTEXT_TYPES,
    ChatContextPayload,
    build_chat_context_block,
    build_contextual_greeting,
)
from models import FaceScan, SkinProfile, User, UserCourse
from lib.services.care_course_builder import build_care_course


def _user(session: Session, email: str = "course.chat@example.com") -> User:
    u = User(
        full_name="Course Chat",
        email=email,
        hashed_password="x",
        city="Cairo",
        country="EG",
        language="en",
        birth_date=datetime(1995, 1, 1).date(),
        email_verified=True,
    )
    session.add(u)
    session.commit()
    session.refresh(u)
    session.add(
        SkinProfile(
            user_id=u.user_id,
            skin_type="oily",
            sensitivity_level="high",
            age_range="25_34",
        )
    )
    session.commit()
    return u


def test_course_in_context_types():
    assert "course" in CONTEXT_TYPES


def test_course_context_block_includes_plan(session: Session):
    user = _user(session)
    face = FaceScan(
        user_id=user.user_id or 0,
        acne_score=5,
        pigmentation_score=6,
        radiance_score=5,
        overall_score=5,
        summary="summary",
        advice="advice",
        concerns=["acne"],
        scan_date=datetime.utcnow(),
    )
    session.add(face)
    session.commit()
    session.refresh(face)

    plan = build_care_course(
        overall_score=5.0,
        issue_codes=["acne"],
        skin_type="oily",
        sensitivity="high",
        course_type="care",
        language="en",
    )
    course = UserCourse(
        user_id=user.user_id or 0,
        type="care",
        duration_weeks=plan["duration_weeks"],
        focus=plan["focus_areas"],
        status="active",
        linked_face_scan_id=face.face_scan_id,
        plan_json=plan,
    )
    session.add(course)
    session.commit()
    session.refresh(course)

    block = build_chat_context_block(
        session,
        user,
        context=ChatContextPayload(type="course", id=course.id),
        language="en",
    )
    low = block.lower()
    assert "active_context_type: course" in low
    assert "care" in low
    assert "focus" in low or "acne" in low
    # Foreign course id → no leak
    other = _user(session, email="course.otherchat@example.com")
    empty = build_chat_context_block(
        session,
        other,
        context=ChatContextPayload(type="course", id=course.id),
        language="en",
    )
    assert "COURSE" not in empty or "general snapshot only" in empty.lower()


def test_course_greeting():
    g = build_contextual_greeting(context_type="course", language="en")
    assert "course" in g["greeting"].lower() or "care" in g["greeting"].lower()
    assert len(g["suggested_questions"]) == 3
    assert "treat" not in g["greeting"].lower()
    assert "cure" not in g["greeting"].lower()
