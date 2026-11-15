"""PROMPT 55A — sensitivity mode + triggers (profile bridge).

Legacy field remains ``sensitivity_level`` (high/medium/low). Old apps that only
send that field keep working: high OR medium => mode "all", low => mode "none"
(PROMPT 55C — medium is protective like high). When ``sensitivity_mode`` is
present it wins and ``sensitivity_level`` is derived (all => high, otherwise low).
"""

from __future__ import annotations

from typing import Iterable

SENSITIVITY_MODES = ("none", "all", "specific")
TRIGGER_CODES = (
    "fragrance",
    "vitamin_c",
    "retinoids",
    "acids",
    "essential_oils",
)

# Error codes for api_error / 422.
ERR_INVALID_MODE = "invalid_sensitivity_mode"
ERR_INVALID_TRIGGER = "invalid_sensitivity_trigger"
ERR_TRIGGERS_REQUIRED = "sensitivity_triggers_required"


class SensitivityResolveError(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _norm_mode(raw: str | None) -> str | None:
    if raw is None:
        return None
    v = str(raw).strip().lower()
    return v or None


def _norm_level(raw: str | None) -> str:
    v = (raw or "").strip().lower()
    if v in {"high", "حساسة", "sensitive", "very_sensitive", "very-sensitive"}:
        return "high"
    if v in {"medium", "moderate", "متوسطة", "متوسط"}:
        return "medium"
    if v in {"low", "عادية", "normal", "غير حساسة"}:
        return "low"
    return "low"


def _norm_triggers(raw: Iterable[str] | None) -> list[str]:
    if not raw:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        code = str(item).strip().lower()
        if not code:
            continue
        if code not in TRIGGER_CODES:
            raise SensitivityResolveError(ERR_INVALID_TRIGGER)
        if code in seen:
            continue
        seen.add(code)
        out.append(code)
    return out


def mode_from_legacy_level(sensitivity_level: str | None) -> str:
    """Old apps: high/medium/sensitive => all; low/unknown => none."""
    return "all" if _norm_level(sensitivity_level) in {"high", "medium"} else "none"


def level_from_mode(mode: str) -> str:
    """Derive legacy sensitivity_level for old clients."""
    return "high" if mode == "all" else "low"


def resolve_sensitivity_fields(
    *,
    sensitivity_mode: str | None = None,
    sensitivity_triggers: list[str] | None = None,
    sensitivity_level: str | None = None,
) -> tuple[str, list[str], str]:
    """Return (mode, triggers, derived_sensitivity_level).

    Raises SensitivityResolveError with a stable error code.
    """
    mode = _norm_mode(sensitivity_mode)
    if mode is not None:
        if mode not in SENSITIVITY_MODES:
            raise SensitivityResolveError(ERR_INVALID_MODE)
        triggers = _norm_triggers(sensitivity_triggers)
        if mode == "specific":
            if not triggers:
                raise SensitivityResolveError(ERR_TRIGGERS_REQUIRED)
        else:
            triggers = []
        return mode, triggers, level_from_mode(mode)

    # Legacy path: only sensitivity_level (or nothing).
    mode = mode_from_legacy_level(sensitivity_level)
    return mode, [], level_from_mode(mode)


def read_profile_sensitivity(skin_profile) -> tuple[str, list[str], str]:
    """Read mode/triggers from a SkinProfile row (with legacy backfill)."""
    stored_mode = getattr(skin_profile, "sensitivity_mode", None)
    stored_triggers = getattr(skin_profile, "sensitivity_triggers", None)
    level = getattr(skin_profile, "sensitivity_level", None)
    if stored_mode:
        try:
            return resolve_sensitivity_fields(
                sensitivity_mode=stored_mode,
                sensitivity_triggers=list(stored_triggers or []),
                sensitivity_level=level,
            )
        except SensitivityResolveError:
            # Corrupt row: fall back to legacy level.
            pass
    mode, triggers, derived = resolve_sensitivity_fields(
        sensitivity_level=level,
    )
    return mode, triggers, derived or _norm_level(level)
