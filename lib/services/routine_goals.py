"""PROMPT 42A — routine builder goals from face scan or general defaults."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlmodel import Session, select

from models import FaceScan

FACE_SCAN_MAX_AGE_DAYS = 30
MAX_SELECTED_GOALS = 3

# General catalog when no recent face scan.
GENERAL_GOAL_CODES: tuple[str, ...] = (
    "pigmentation",
    "acne",
    "radiance",
    "hydration",
    "oil_control",
)

# Face-scan derived goal codes (ordered).
FACE_GOAL_CODES: tuple[str, ...] = (
    "acne",
    "pigmentation",
    "hydration",
    "radiance",
    "oil_control",
    "sensitivity",
    "fine_lines",
)

# Canonical concern code → routine goal code (PROMPT 46B — no display-text match).
_CONCERN_TO_GOAL: dict[str, str] = {
    "acne": "acne",
    "pigmentation": "pigmentation",
    "dryness": "hydration",
    "dullness": "radiance",
    "oiliness": "oil_control",
    "sensitivity": "sensitivity",
    "redness": "sensitivity",
    "texture": "radiance",
    "dark_circles": "radiance",
    "fine_lines": "fine_lines",
}


def derive_goals_from_face_scan(scan: FaceScan) -> list[str]:
    """Map face-scan concern CODES + scores onto goal codes.

    Concerns are normalized via data/concern_aliases.json so Arabic or English
    stored labels both yield English codes before goal mapping.
    """
    from lib.services.concern_normalize import normalize_concerns

    concerns = normalize_concerns(list(getattr(scan, "concerns", None) or []))

    # Score heuristics: lower scores (1-10, higher=better for acne/pigmentation/
    # radiance in this schema) suggest a goal when clearly weak.
    scores = {
        "acne": int(getattr(scan, "acne_score", 0) or 0),
        "pigmentation": int(getattr(scan, "pigmentation_score", 0) or 0),
        "radiance": int(getattr(scan, "radiance_score", 0) or 0),
    }

    hits: list[str] = []
    for concern in concerns:
        goal = _CONCERN_TO_GOAL.get(concern)
        if goal and goal not in hits:
            hits.append(goal)

    if 0 < scores["acne"] <= 5 and "acne" not in hits:
        hits.append("acne")
    if 0 < scores["pigmentation"] <= 5 and "pigmentation" not in hits:
        hits.append("pigmentation")
    if 0 < scores["radiance"] <= 5 and "radiance" not in hits:
        hits.append("radiance")

    # Unknown / empty concerns must still yield a non-empty goal set.
    if not hits:
        hits = ["radiance"]

    # Preserve FACE_GOAL_CODES order, unique.
    ordered: list[str] = []
    for code in FACE_GOAL_CODES:
        if code in hits and code not in ordered:
            ordered.append(code)
    return ordered or ["radiance"]


def latest_face_scan(session: Session, user_id: int) -> FaceScan | None:
    return session.exec(
        select(FaceScan)
        .where(FaceScan.user_id == user_id)
        .order_by(FaceScan.scan_date.desc())
    ).first()


def face_scan_is_fresh(
    scan: FaceScan | None,
    *,
    now: datetime | None = None,
    max_age_days: int = FACE_SCAN_MAX_AGE_DAYS,
) -> bool:
    if scan is None:
        return False
    now = now or datetime.utcnow()
    scanned = getattr(scan, "scan_date", None)
    if scanned is None:
        return False
    # Compare naive UTC walls.
    if getattr(scanned, "tzinfo", None) is not None:
        scanned = scanned.replace(tzinfo=None)
    if getattr(now, "tzinfo", None) is not None:
        now = now.replace(tzinfo=None)
    return scanned >= (now - timedelta(days=max_age_days))


def build_routine_goals(
    session: Session,
    *,
    user_id: int,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Return available goals + source for the builder."""
    scan = latest_face_scan(session, user_id)
    if face_scan_is_fresh(scan, now=now):
        codes = derive_goals_from_face_scan(scan)  # type: ignore[arg-type]
        if codes:
            return {
                "source": "face_scan",
                "goals": [{"code": c} for c in codes],
                "max_select": MAX_SELECTED_GOALS,
                "face_scan_id": int(getattr(scan, "face_scan_id", 0) or 0) or None,
            }
    return {
        "source": "general",
        "goals": [{"code": c} for c in GENERAL_GOAL_CODES],
        "max_select": MAX_SELECTED_GOALS,
        "face_scan_id": None,
    }


def normalize_selected_goals(
    selected: list[str] | None,
    *,
    allowed: list[str] | None = None,
    max_select: int = MAX_SELECTED_GOALS,
) -> list[str]:
    """Dedupe + cap selected goal codes (max 3)."""
    allowed_set = set(allowed) if allowed is not None else None
    out: list[str] = []
    for raw in selected or []:
        code = str(raw or "").strip().lower().replace(" ", "_").replace("-", "_")
        if not code:
            continue
        if allowed_set is not None and code not in allowed_set:
            # Accept known catalogs even if not in this response's list.
            if code not in GENERAL_GOAL_CODES and code not in FACE_GOAL_CODES:
                continue
        if code in out:
            continue
        out.append(code)
        if len(out) >= max_select:
            break
    return out
