"""Deterministic normalization for PROMPT 46 contract fixtures."""

from __future__ import annotations

import json
import re
from typing import Any

_ISO_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?"
)
_FIXED_TS = "2026-01-15T12:00:00Z"
_ID_KEYS = {
    "scan_id",
    "id",
    "course_id",
    "user_id",
    "message_id",
    "reward_id",
}


def _normalize(obj: Any, *, id_counter: list[int] | None = None) -> Any:
    if id_counter is None:
        id_counter = [1]
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k in sorted(obj.keys()):
            v = obj[k]
            if k in _ID_KEYS and isinstance(v, int):
                out[k] = id_counter[0]
                id_counter[0] += 1
            elif isinstance(v, str) and _ISO_RE.fullmatch(v.strip()):
                out[k] = _FIXED_TS
            elif k in {"resets_at", "scan_date", "created_at", "updated_at", "started_at", "ended_at"}:
                if isinstance(v, str) and v:
                    out[k] = _FIXED_TS
                else:
                    out[k] = _normalize(v, id_counter=id_counter)
            else:
                out[k] = _normalize(v, id_counter=id_counter)
        return out
    if isinstance(obj, list):
        return [_normalize(x, id_counter=id_counter) for x in obj]
    if isinstance(obj, str) and _ISO_RE.fullmatch(obj.strip()):
        return _FIXED_TS
    return obj


def stable_json(obj: Any) -> str:
    normalized = _normalize(obj)
    return json.dumps(normalized, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def loads_stable(text: str) -> Any:
    return json.loads(text)
