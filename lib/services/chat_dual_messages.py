"""PROMPT 55C — parse {"m1","m2"} chat JSON into two bubbles + combined reply."""

from __future__ import annotations

import json


def parse_dual_messages(raw: str) -> tuple[str, str, str]:
    """Return ``(m1, m2, reply)``.

    Valid JSON with ``m1``/``m2`` → those strings.
    Malformed / missing → whole raw string as ``m1``, ``m2=""``.
    ``reply`` is ``m1 + "\\n\\n" + m2`` when ``m2`` is non-empty, else ``m1``.
    """
    text = (raw or "").strip()
    m1 = text
    m2 = ""
    if text:
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            data = None
        if isinstance(data, dict) and "m1" in data:
            m1 = str(data.get("m1") or "").strip()
            m2 = str(data.get("m2") or "").strip()
            if not m1 and m2:
                m1, m2 = m2, ""
    reply = f"{m1}\n\n{m2}" if m2 else m1
    return m1, m2, reply
