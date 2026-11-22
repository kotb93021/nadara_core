"""PROMPT 50B/50C — ingredient source policy for scan verdicts.

MIN_INGREDIENTS_FOR_VERDICT applies to looked-up lists (OBF / web_search),
NOT to ingredients read from the pack photo.

SCAN-1 FINISH-2: OBF/web lists with >= MIN (=5) ingredients that pass the
other validators are basis full / verdict. Lists with 1–4 OBF/web ingredients
are kept as basis partial (merged with printed-info claims); never invented.
Photo lists remain any length >= 1 = full. Other validators (>=75%
dictionary-known, not truncated, not marketing, claim consistency,
multi-formula) still apply upstream.

Sources:
- label / photo → verdict allowed (any length after usable_inci_from_photo)
- open_beauty_facts → verdict only if count >= MIN; else partial
- web_search → same as OBF AND requires grounding_host
- model_knowledge → never verdict; verification=unverified; no quota
- identity_only → no list; no score; no quota
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

# Config constant — document wording in docs/EXPERT_REVIEW.md / SCAN_RESOLUTION.md.
# History: 12 (pre-SCAN-1) → 3 (FINISH C) → 5 (FINISH-2 owner list-size rule).
MIN_INGREDIENTS_FOR_VERDICT = 5

OBF_ATTRIBUTION = "Product data: Open Beauty Facts (ODbL)"


def count_ingredients(ingredients_text: str) -> int:
    """Count comma-separated INCI items, preferring an INGREDIENTS: line."""
    raw = ingredients_text or ""
    for line in raw.splitlines():
        if line.upper().startswith("INGREDIENTS:"):
            raw = line.split(":", 1)[1]
            break
    parts = [p.strip() for p in raw.replace("\n", ",").split(",") if p.strip()]
    parts = [
        p
        for p in parts
        if not re.match(r"^(PRODUCT|BRAND)\s*:", p, flags=re.IGNORECASE)
    ]
    return len(parts)


def list_ingredients(ingredients_text: str) -> list[str]:
    raw = ingredients_text or ""
    for line in raw.splitlines():
        if line.upper().startswith("INGREDIENTS:"):
            raw = line.split(":", 1)[1]
            break
    parts = [p.strip() for p in raw.replace("\n", ",").split(",") if p.strip()]
    return [
        p
        for p in parts
        if not re.match(r"^(PRODUCT|BRAND)\s*:", p, flags=re.IGNORECASE)
    ]


def host_from_url(url: str) -> str:
    """Store only the host (no path/query) for grounding attribution."""
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")
        host = (parsed.hostname or "").strip().lower()
        return host
    except Exception:
        return ""


@dataclass(frozen=True)
class IngredientTierDecision:
    allow_verdict: bool
    ingredients_partial: bool
    verification: str  # verified | unverified
    analysis_source: str  # ingredients_from_photo | name_lookup | identity_only
    confidence: str  # exact | lower | none
    counts_toward_quota: bool
    notice_key: str  # lookup | partial | unverified | identity | ""


def decide_ingredient_tier(
    *,
    ingredients_source: str,
    ingredients_text: str,
    grounding_host: str = "",
) -> IngredientTierDecision:
    """Apply PROMPT 50C source-of-ingredients policy."""
    src = (ingredients_source or "label").strip().lower()
    count = count_ingredients(ingredients_text)

    if src in {"", "label", "photo"}:
        return IngredientTierDecision(
            allow_verdict=True,
            ingredients_partial=False,
            verification="verified",
            analysis_source="ingredients_from_photo",
            confidence="exact",
            counts_toward_quota=True,
            notice_key="",
        )

    if src == "none" or src == "identity_only":
        return IngredientTierDecision(
            allow_verdict=False,
            ingredients_partial=False,
            verification="unverified",
            analysis_source="identity_only",
            confidence="none",
            counts_toward_quota=False,
            notice_key="identity",
        )

    if src == "model_knowledge":
        return IngredientTierDecision(
            allow_verdict=False,
            ingredients_partial=False,
            verification="unverified",
            analysis_source="name_lookup",
            confidence="lower",
            counts_toward_quota=False,
            notice_key="unverified",
        )

    if src == "web_search":
        host = (grounding_host or "").strip().lower()
        if not host:
            # Ungrounded web result must not produce a scored report.
            return IngredientTierDecision(
                allow_verdict=False,
                ingredients_partial=False,
                verification="unverified",
                analysis_source="name_lookup",
                confidence="lower",
                counts_toward_quota=False,
                notice_key="unverified",
            )
        if count < MIN_INGREDIENTS_FOR_VERDICT:
            return IngredientTierDecision(
                allow_verdict=False,
                ingredients_partial=True,
                verification="verified",
                analysis_source="name_lookup",
                confidence="lower",
                counts_toward_quota=True,
                notice_key="partial",
            )
        return IngredientTierDecision(
            allow_verdict=True,
            ingredients_partial=False,
            verification="verified",
            analysis_source="name_lookup",
            confidence="lower",
            counts_toward_quota=True,
            notice_key="lookup",
        )

    if src in {"open_beauty_facts", "local_catalog"}:
        if count < MIN_INGREDIENTS_FOR_VERDICT:
            return IngredientTierDecision(
                allow_verdict=False,
                ingredients_partial=True,
                verification="verified",
                analysis_source="name_lookup",
                confidence="lower",
                counts_toward_quota=True,
                notice_key="partial",
            )
        return IngredientTierDecision(
            allow_verdict=True,
            ingredients_partial=False,
            verification="verified",
            analysis_source="name_lookup",
            confidence="lower",
            counts_toward_quota=True,
            notice_key="lookup",
        )

    # Unknown source — conservative: no verdict.
    return IngredientTierDecision(
        allow_verdict=False,
        ingredients_partial=False,
        verification="unverified",
        analysis_source="name_lookup",
        confidence="lower",
        counts_toward_quota=False,
        notice_key="unverified",
    )


def is_partial_ingredient_list(
    ingredients_text: str,
    *,
    ingredients_source: str = "label",
) -> bool:
    """Backward-compatible helper — photo lists are never partial by count."""
    decision = decide_ingredient_tier(
        ingredients_source=ingredients_source,
        ingredients_text=ingredients_text,
    )
    return decision.ingredients_partial
