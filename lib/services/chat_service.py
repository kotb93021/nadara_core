"""Ciloria AI chat v2 — context, distress gate, in-flight + min-interval guards.

Quota reserve/release lives in tier_gate; routes call this after reserving.
Profile context is built from the DB only — never from free-form client text.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from sqlmodel import Session, select

from ai_service import (
    _PHASE_PROMPT_LOCK,
    _normalize_cycle_phase,
    _normalize_language,
    first_name,
    generate_chat_reply,
)
from lib.services.latest_routine import (
    compact_routine_for_chat,
    format_routine_prompt_lines,
)
from models import (
    ChatMessage,
    FaceScan,
    ScanHistory,
    SkinProfile,
    User,
    UserLatestRoutine,
)

CHAT_FEATURE = "ai_chat"
CHAT_MAX_INPUT_CHARS = 500
CHAT_HISTORY_MESSAGE_LIMIT = 12  # 6 exchanges
CHAT_RETENTION_DAYS = 30
# Soft anti-spam between settled sends (in-process; not a substitute for quota).
# Overridable in tests via monkeypatch on this module attribute.
CHAT_MIN_INTERVAL_SECONDS = 2.0

ChatSource = Literal[
    "home",
    "owned_routine",
    "face_scan",
    "product_scan",
    "daily_tip",
    "treatment",
]

CHAT_SOURCES: frozenset[str] = frozenset(
    {
        "home",
        "owned_routine",
        "face_scan",
        "product_scan",
        "daily_tip",
        "treatment",
    }
)

# In-process guards (single uvicorn worker). Multi-worker: reserve still
# protects quota; in-flight may allow one concurrent request per worker.
_inflight_lock = threading.Lock()
_inflight_users: set[int] = set()
_last_send_at: dict[int, float] = {}
_last_send_lock = threading.Lock()


class ChatInFlightError(Exception):
    """User already has a chat generation in progress."""


class ChatRateLimitError(Exception):
    """Minimum interval between chat sends not met."""


@dataclass
class DistressResult:
    reply: str
    kind: str = "distress_support"


_DISTRESS_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\b(suicid|kill myself|end my life|self[-\s]?harm|want to die|cutting)\b",
        r"(انتحار|أنتحر|انتحر|عايزة أموت|عايزه اموت|أذى نفسي|اذى نفسي|"
        r"أؤذي نفسي|اؤذي نفسي|أجرح نفسي|اجرح نفسي|مش عايزة أعيش|مش عايزه اعيش)",
        r"\b(anorexi|bulimi|purge|binge eat|starving myself)\b",
        r"(فقدان الشهية|الشره المرضي|أتقيأ عشان|اتقيأ عشان|هَوس الأكل|هوس الاكل)",
    )
]


def detect_distress(message: str) -> DistressResult | None:
    text = (message or "").strip()
    if not text:
        return None
    for pattern in _DISTRESS_PATTERNS:
        if pattern.search(text):
            lang_ar = not bool(re.search(r"[A-Za-z]{4,}", text)) or bool(
                re.search(r"[\u0600-\u06FF]", text)
            )
            if lang_ar:
                reply = (
                    "أنا قلقة عليكي. مش هقدر أساعد في الموضوع ده هنا. "
                    "لو تقدري، كلّمي حد بتثقي فيه أو متخصص دلوقتي — "
                    "إنتِ مش لوحدك، وفي ناس تقدر تساعد."
                )
            else:
                reply = (
                    "I'm concerned about you. I can't help with this here. "
                    "Please reach out to someone you trust or a professional "
                    "right away — you're not alone."
                )
            return DistressResult(reply=reply)
    return None


def acquire_chat_inflight(user_id: int) -> None:
    with _inflight_lock:
        if user_id in _inflight_users:
            raise ChatInFlightError("chat_in_flight")
        min_interval = float(CHAT_MIN_INTERVAL_SECONDS)
        if min_interval > 0:
            with _last_send_lock:
                last = _last_send_at.get(user_id)
                if last is not None and (time.monotonic() - last) < min_interval:
                    raise ChatRateLimitError("chat_min_interval")
        _inflight_users.add(user_id)


def release_chat_inflight(user_id: int, *, mark_sent: bool = False) -> None:
    with _inflight_lock:
        _inflight_users.discard(user_id)
    if mark_sent:
        with _last_send_lock:
            _last_send_at[user_id] = time.monotonic()


def reset_chat_guards_for_tests() -> None:
    """Clear in-process guards between pytest cases."""
    with _inflight_lock:
        _inflight_users.clear()
    with _last_send_lock:
        _last_send_at.clear()


def validate_source(source: str | None) -> str:
    value = (source or "home").strip().lower()
    if value not in CHAT_SOURCES:
        raise ValueError(f"invalid_chat_source:{value}")
    return value


def resolve_context_id(
    session: Session,
    *,
    user_id: int,
    source: str,
    context_id: int | None,
) -> None:
    """Ensure optional context_id belongs to the authenticated user.

    Free-form client context is ignored by design — only this ownership check.
    """
    if context_id is None:
        return

    if source == "face_scan" or source == "treatment":
        row = session.get(FaceScan, context_id)
        if row is None or row.user_id != user_id:
            raise PermissionError("context_id_forbidden")
        return

    if source == "product_scan":
        row = session.get(ScanHistory, context_id)
        if row is None or row.user_id != user_id:
            raise PermissionError("context_id_forbidden")
        return

    # home / owned_routine / daily_tip: context_id is not used; reject if sent
    # so clients cannot smuggle foreign ids.
    raise PermissionError("context_id_not_applicable")


def _latest_cycle_phase(session: Session, user_id: int) -> str:
    from models import MenstrualCycle

    cycle = session.exec(
        select(MenstrualCycle)
        .where(MenstrualCycle.user_id == user_id)
        .order_by(MenstrualCycle.cycle_start_date.desc())
    ).first()
    if cycle is None:
        return "normal"
    return _normalize_cycle_phase(cycle.current_phase)


def build_profile_summary(
    session: Session,
    user: User,
    *,
    source: str = "home",
    context_id: int | None = None,
) -> tuple[str, str]:
    """Compact server-built summary. Returns (summary_text, locked_phase).

    Latest routine + owned products come from UserLatestRoutine (sanitized,
    treated as untrusted data in the prompt). Face-scan / product-scan rows
    are included when context_id points at the user's own record, else the
    latest face scan is used as a soft hint.
    """
    user_id = user.user_id or 0
    skin = session.exec(
        select(SkinProfile).where(SkinProfile.user_id == user_id)
    ).first()
    phase = _latest_cycle_phase(session, user_id)
    phase_lock = _PHASE_PROMPT_LOCK.get(phase, _PHASE_PROMPT_LOCK["normal"])

    parts: list[str] = [
        f"- first_name: {first_name(user.full_name) or 'user'}",
        f"- country: {(user.country or 'EG').upper()}",
        f"- skin_type: {(skin.skin_type if skin else '') or 'unknown'}",
        f"- sensitivity: {(skin.sensitivity_level if skin else '') or 'unknown'}",
        f"- age_range: {(skin.age_range if skin else '') or 'unknown'}",
        f"- locked_cycle_phase_id: {phase}",
        f"- locked_cycle_phase_meaning: {phase_lock}",
    ]

    face: FaceScan | None = None
    if context_id is not None and source in {"face_scan", "treatment"}:
        face = session.get(FaceScan, context_id)
    if face is None:
        face = session.exec(
            select(FaceScan)
            .where(FaceScan.user_id == user_id)
            .order_by(FaceScan.scan_date.desc())
        ).first()
    if face is not None:
        concerns = face.concerns if isinstance(face.concerns, list) else []
        parts.append(
            "- latest_face_scan: "
            f"overall={face.overall_score}, acne={face.acne_score}, "
            f"pigmentation={face.pigmentation_score}, "
            f"radiance={face.radiance_score}, "
            f"concerns={','.join(str(c) for c in concerns[:5]) or 'none'}; "
            f"summary={(face.summary or '')[:160]}"
        )

    if context_id is not None and source == "product_scan":
        scan = session.get(ScanHistory, context_id)
        if scan is not None and scan.user_id == user_id:
            parts.append(
                "- product_scan_context: "
                f"safety_score={scan.safety_score}, "
                f"skin_ok={scan.skin_type_compatibility}; "
                f"verdict={(scan.medical_verdict or '')[:120]}"
            )

    latest = session.exec(
        select(UserLatestRoutine).where(UserLatestRoutine.user_id == user_id)
    ).first()
    parts.extend(format_routine_prompt_lines(compact_routine_for_chat(latest)))
    parts.append(f"- entry_source: {source}")

    summary = "\n".join(parts)
    # Soft token budget: keep under ~600 tokens (~2.4k chars rough).
    if len(summary) > 2400:
        summary = summary[:2400] + "…"
    return summary, phase


def load_chat_history(
    session: Session,
    *,
    user_id: int,
    limit: int = CHAT_HISTORY_MESSAGE_LIMIT,
) -> list[ChatMessage]:
    rows = session.exec(
        select(ChatMessage)
        .where(ChatMessage.user_id == user_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(max(1, min(limit, 40)))
    ).all()
    return list(reversed(rows))


def persist_exchange(
    session: Session,
    *,
    user_id: int,
    source: str,
    user_text: str,
    assistant_text: str,
) -> ChatMessage:
    user_row = ChatMessage(
        user_id=user_id,
        role="user",
        text=user_text,
        source=source,
    )
    assistant_row = ChatMessage(
        user_id=user_id,
        role="assistant",
        text=assistant_text,
        source=source,
    )
    session.add(user_row)
    session.add(assistant_row)
    session.commit()
    session.refresh(assistant_row)
    return assistant_row


def generate_settled_reply(
    session: Session,
    user: User,
    *,
    message: str,
    language: str,
    source: str,
    context_id: int | None,
) -> str:
    """Call Gemini with DB profile + history. Raises on failure / phase block."""
    summary, phase = build_profile_summary(
        session, user, source=source, context_id=context_id
    )
    history_rows = load_chat_history(session, user_id=user.user_id or 0)
    history = [{"role": r.role, "text": r.text} for r in history_rows]
    return generate_chat_reply(
        user_message=message,
        profile_summary=summary,
        history=history,
        language=_normalize_language(language),
        country_code=getattr(user, "country", None) or "EG",
        user_name=first_name(user.full_name),
        locked_phase=phase,
    )


def purge_expired_chat_messages(
    session: Session,
    *,
    retention_days: int = CHAT_RETENTION_DAYS,
    now: datetime | None = None,
) -> int:
    """Delete chat rows older than retention_days. Returns deleted count."""
    current = now or datetime.now(timezone.utc).replace(tzinfo=None)
    cutoff = current - timedelta(days=retention_days)
    rows = session.exec(
        select(ChatMessage).where(ChatMessage.created_at < cutoff)
    ).all()
    count = 0
    for row in rows:
        session.delete(row)
        count += 1
    if count:
        session.commit()
    return count


def delete_user_chat_messages(session: Session, user_id: int) -> int:
    rows = session.exec(
        select(ChatMessage).where(ChatMessage.user_id == user_id)
    ).all()
    for row in rows:
        session.delete(row)
    if rows:
        session.commit()
    return len(rows)
