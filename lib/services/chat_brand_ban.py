"""Chat brand/product recommendation ban — data-file needles + allowlist.

Ciloria may talk about ingredient types and textures, and may echo products
the user named or that appear in her saved routine/scan history. She must not
recommend or rank other commercial brands.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

_DATA_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "chat_banned_brands.txt"
)

_BRACKETED_NAME_RE = re.compile(r"\[([^\]]{2,80})\]")


@lru_cache(maxsize=1)
def load_banned_brand_needles() -> tuple[str, ...]:
    """Load banned needles from ``lib/data/chat_banned_brands.txt``.

    Missing or empty file raises — a silent empty list would disable the ban.
    """
    if not _DATA_PATH.is_file():
        raise RuntimeError(
            f"chat_banned_brands.txt missing at {_DATA_PATH} — "
            "refusing to start with brand ban disabled"
        )
    out: list[str] = []
    seen: set[str] = set()
    for raw in _DATA_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key = line.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(line)
    if not out:
        raise RuntimeError(
            f"chat_banned_brands.txt empty at {_DATA_PATH} — "
            "refusing to start with brand ban disabled"
        )
    # Longer needles first so "la roche" wins over short fragments.
    out.sort(key=lambda s: len(s), reverse=True)
    return tuple(out)


def ensure_banned_brands_ready() -> int:
    """Load the ban list at startup; log count; raise if missing/empty."""
    needles = load_banned_brand_needles()
    print(f"chat_banned_brands loaded: {len(needles)} entries", flush=True)
    return len(needles)


def _haystack(*blobs: str) -> str:
    return "\n".join(b for b in blobs if b).casefold()


def extract_allowed_names(
    *,
    user_message: str = "",
    history: list[dict[str, str]] | None = None,
    profile_summary: str = "",
) -> str:
    """Blob of names the model may echo (user text + routine/scan brackets)."""
    parts: list[str] = [user_message or "", profile_summary or ""]
    for turn in history or []:
        role = (turn.get("role") or "").strip().lower()
        if role != "user":
            continue
        parts.append(turn.get("text") or turn.get("content") or "")
    for match in _BRACKETED_NAME_RE.finditer(profile_summary or ""):
        parts.append(match.group(1))
    return "\n".join(p for p in parts if p)


def chat_contains_banned_brand(
    reply: str,
    *,
    allowed_text: str = "",
) -> list[str]:
    """Return banned needles found in ``reply`` that are not in ``allowed_text``."""
    text = (reply or "").strip()
    if not text:
        return []
    hay = text.casefold()
    allowed = (allowed_text or "").casefold()
    hits: list[str] = []
    for needle in load_banned_brand_needles():
        n = needle.casefold()
        if len(n) < 2:
            continue
        if n not in hay:
            continue
        if n in allowed:
            continue
        hits.append(needle)
    return hits


def chat_has_brand_recommendation(
    reply: str,
    *,
    user_message: str = "",
    history: list[dict[str, str]] | None = None,
    profile_summary: str = "",
) -> bool:
    """True when the reply names a banned brand not on the user allowlist."""
    allowed = extract_allowed_names(
        user_message=user_message,
        history=history,
        profile_summary=profile_summary,
    )
    return bool(chat_contains_banned_brand(reply, allowed_text=allowed))


def brand_recommendation_fallback(*, language: str = "ar") -> str:
    """Localized soft fallback: what to look for + invite a scan.

    Offline review: docs/EXPERT_REVIEW.md → chat.brand_ban_fallback
    """
    lang = (language or "ar").strip().lower()
    if lang.startswith("ar"):
        return (
            "مقدرش أرشّح براند أو منتج معيّن. دوري على نوع المكونات والقوام "
            "اللي يناسب بشرتك، ولو لقيتي منتج اسكنيه من جوّه التطبيق وأقولك "
            "إيه اللي فيه وإيه اللي تدوري عليه."
        )
    return (
        "I don't recommend specific brands or products. Look for ingredient "
        "types and textures that fit your skin, and scan a product you find "
        "in the app so I can walk through what to look for."
    )
