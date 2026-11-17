"""PROMPT 55C/55D — parse {"m1","m2"} chat JSON into two bubbles + combined reply."""

from __future__ import annotations

import json
import re

# Soft cap so a runaway model reply does not flood the UI / DB.
_MAX_PART_CHARS = 500


def _strip_code_fence(text: str) -> str:
    raw = (text or "").strip()
    if not raw.startswith("```"):
        return raw
    # ```json\n...\n``` or ```\n...\n```
    body = re.sub(r"^```(?:json|JSON)?\s*", "", raw)
    body = re.sub(r"\s*```$", "", body)
    return body.strip()


def _truncate(text: str, limit: int = _MAX_PART_CHARS) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rstrip()
    # Prefer ending on a sentence boundary when possible.
    for sep in (". ", "! ", "? ", ".\n", "؟", "…"):
        idx = cut.rfind(sep)
        if idx >= int(limit * 0.5):
            return cut[: idx + len(sep)].rstrip()
    return cut.rstrip() + "…"


def parse_dual_messages(raw: str) -> tuple[str, str, str]:
    """Return ``(m1, m2, reply)``.

    Valid JSON with ``m1``/``m2`` → those strings (optionally inside code fences).
    Malformed / missing → whole raw string as ``m1``, ``m2=""``.
    Very long parts are truncated sensibly. Never returns an empty ``reply``
    when ``raw`` had content — falls back to a short placeholder only if both
    parts collapse to empty after strip/truncate.
    """
    text = (raw or "").strip()
    if not text:
        return "", "", ""

    candidate = _strip_code_fence(text)
    m1 = text
    m2 = ""
    data = None
    try:
        data = json.loads(candidate)
    except (json.JSONDecodeError, TypeError):
        data = None

    if isinstance(data, dict) and ("m1" in data or "m2" in data):
        m1 = str(data.get("m1") or "").strip()
        m2 = str(data.get("m2") or "").strip()
        if not m1 and m2:
            m1, m2 = m2, ""
        if not m1 and not m2:
            # Empty JSON parts — keep a non-empty bubble from the raw text.
            m1 = candidate or text

    m1 = _truncate(m1)
    m2 = _truncate(m2) if m2 else ""
    if not m1 and m2:
        m1, m2 = m2, ""
    if not m1:
        m1 = "…"
    reply = f"{m1}\n\n{m2}" if m2 else m1
    return m1, m2, reply
