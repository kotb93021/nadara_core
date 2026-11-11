"""PROMPT 43A/46 — persist / load care courses (one active per user)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlmodel import Session, select

from lib.services.care_course_builder import build_care_course, course_type_for_score
from models import FaceScan, SkinProfile, UserCourse


def get_active_course(session: Session, user_id: int) -> UserCourse | None:
    return session.exec(
        select(UserCourse)
        .where(UserCourse.user_id == user_id)
        .where(UserCourse.status == "active")
        .order_by(UserCourse.start_at.desc())
    ).first()


def get_course_for_user(
    session: Session, user_id: int, course_id: int
) -> UserCourse | None:
    row = session.get(UserCourse, course_id)
    if row is None or row.user_id != user_id:
        return None
    return row


def latest_face_scan(session: Session, user_id: int) -> FaceScan | None:
    return session.exec(
        select(FaceScan)
        .where(FaceScan.user_id == user_id)
        .order_by(FaceScan.scan_date.desc())
    ).first()


def course_to_dict(row: UserCourse) -> dict[str, Any]:
    plan = dict(row.plan_json or {})
    focus = list(row.focus or []) or list(plan.get("focus") or plan.get("focus_areas") or [])
    duration_days = int(
        plan.get("duration_days") or (int(row.duration_weeks or 0) * 7) or 0
    )
    # Progress fields (PROMPT 46B Part 4) — computed from start_at.
    current_day = 1
    current_week = 1
    if row.start_at is not None:
        start = row.start_at
        if getattr(start, "tzinfo", None) is not None:
            start = start.replace(tzinfo=None)
        elapsed = max(0, (datetime.utcnow() - start).days)
        current_day = elapsed + 1
        if duration_days > 0:
            current_day = min(current_day, duration_days)
        current_week = (elapsed // 7) + 1
        weeks = int(row.duration_weeks or 0) or max(1, (duration_days + 6) // 7)
        current_week = min(max(1, current_week), weeks)
    progress = {
        "current_day": current_day,
        "current_week": current_week,
        "duration_days": duration_days,
        "duration_weeks": int(row.duration_weeks or 0),
        "fraction": round(current_day / duration_days, 4) if duration_days else 0.0,
    }
    # PROMPT 46C F3 — single top-level copy (no nested plan / focus_areas).
    # Mobile reads focus + weekly_outline + title/durations/disclaimer at top level.
    # Pre-care-course APKs never called /care-course; current +11 client does.
    return {
        "id": row.id,
        "type": row.type,
        "status": row.status,
        "start_at": row.start_at.isoformat() if row.start_at else None,
        "duration_weeks": row.duration_weeks,
        "duration_days": duration_days,
        "current_day": current_day,
        "current_week": current_week,
        "progress": progress,
        "focus": focus,
        "linked_face_scan_id": row.linked_face_scan_id,
        "title": plan.get("title"),
        "weekly_outline": plan.get("weekly_outline") or [],
        "cautions": plan.get("cautions") or [],
        "rescan_checkpoint_week": plan.get("rescan_checkpoint_week"),
        "repeating": bool(plan.get("repeating")),
        "disclaimer": plan.get("disclaimer"),
    }


def start_care_course(
    session: Session,
    *,
    user_id: int,
    course_type: str | None = None,
    language: str = "en",
    cycle_phase: str | None = None,
    replace_active: bool = True,
) -> UserCourse:
    """Create a course from the latest face scan.

    PROMPT 46: replaces any active course (one source of truth on the server).
    Type is derived from overall_score (<9 care, else maintenance).
    """
    face = latest_face_scan(session, user_id)
    if face is None:
        raise RuntimeError("care_course_face_scan_required")

    overall = getattr(face, "overall_score", None)
    derived = course_type_for_score(overall)
    kind = str(course_type or derived).strip().lower() or derived
    if kind not in {"care", "maintenance"}:
        raise RuntimeError("care_course_type_invalid")
    if kind != derived:
        raise RuntimeError("care_course_type_invalid")

    if replace_active:
        active = get_active_course(session, user_id)
        if active is not None:
            active.status = "stopped"
            active.updated_at = datetime.utcnow()
            session.add(active)
            session.commit()

    profile = session.exec(
        select(SkinProfile).where(SkinProfile.user_id == user_id)
    ).first()
    skin_type = profile.skin_type if profile else None
    sensitivity = profile.sensitivity_level if profile else None

    from lib.services.concern_normalize import normalize_concerns

    plan = build_care_course(
        overall_score=overall,
        issue_codes=normalize_concerns(list(face.concerns or [])),
        skin_type=skin_type,
        sensitivity=sensitivity,
        cycle_phase=cycle_phase,
        course_type=kind,
        language=language,
    )

    row = UserCourse(
        user_id=user_id,
        type=kind,
        start_at=datetime.utcnow(),
        duration_weeks=int(plan["duration_weeks"]),
        focus=list(plan.get("focus") or []),
        status="active",
        linked_face_scan_id=face.face_scan_id,
        plan_json=plan,
        updated_at=datetime.utcnow(),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def set_course_status(
    session: Session,
    *,
    user_id: int,
    course_id: int,
    status: str,
) -> UserCourse:
    row = get_course_for_user(session, user_id, course_id)
    if row is None:
        raise RuntimeError("care_course_not_found")
    row.status = status
    row.updated_at = datetime.utcnow()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row
