"""SCAN-1 MAIN Part 4 — pure validators for OBF / photo / web ingredient lists."""

from __future__ import annotations

import logging
import re
from typing import Iterable

from lib.services.product_identity import ProductIdentity
from lib.services.sensitivity_triggers import (
    TRIGGER_CODE_TO_NAMES,
    normalize_inci_token,
)

logger = logging.getLogger(__name__)

# Seed dictionary: common INCI + trigger synonyms. No scraping.
_EXTRA_KNOWN: frozenset[str] = frozenset(
    {
        "aqua",
        "water",
        "eau",
        "glycerin",
        "glycerine",
        "niacinamide",
        "panthenol",
        "tocopherol",
        "tocopheryl acetate",
        "phenoxyethanol",
        "citric acid",
        "xanthan gum",
        "sodium benzoate",
        "caprylyl glycol",
        "allantoin",
        "squalane",
        "hyaluronic acid",
        "sodium hyaluronate",
        "salicylic acid",
        "glycolic acid",
        "lactic acid",
        "cocos nucifera oil",
        "coconut oil",
        "parfum",
        "fragrance",
        "aroma",
        "dimethicone",
        "cyclopentasiloxane",
        "methylparaben",
        "propylparaben",
        "butylparaben",
        "ethylparaben",
        "keratin",
        "aloe barbadensis leaf juice",
        "aloe vera",
        "cyperus esculentus oil",
        "propyleneglycol",
        "propylene glycol",
        "butylene glycol",
        "caprylic/capric triglyceride",
        "cetyl alcohol",
        "cetearyl alcohol",
        "stearic acid",
        "carbomer",
        "disodium edta",
        "sodium hydroxide",
        "potassium sorbate",
        "benzyl alcohol",
        "limonene",
        "linalool",
        "ci 77891",
        "titanium dioxide",
        "zinc oxide",
    }
)


def _known_dictionary() -> set[str]:
    known = set(_EXTRA_KNOWN)
    for names in TRIGGER_CODE_TO_NAMES.values():
        for n in names:
            known.add(normalize_inci_token(n))
    return known


_KNOWN = _known_dictionary()

_TRUNC_MARKERS = ("…", "...", "more", "and more", "etc")
_SENTENCE_PUNCT = re.compile(r"[.!?].*\s+\w+")
_SILICONE_NEEDLES = (
    "dimethicone",
    "cyclopentasiloxane",
    "cyclomethicone",
    "siloxane",
    "silicone",
)
_PARABEN_RE = re.compile(r"paraben", re.I)
_FRAGRANCE_NEEDLES = ("parfum", "fragrance", "aroma")


def normalize_inci_items(raw: str | Iterable[str]) -> list[str]:
    if isinstance(raw, str):
        text = raw.replace("\u00b7", ",").replace("·", ",")
        parts = re.split(r"[,;\n]+", text)
    else:
        parts = list(raw)
    out: list[str] = []
    seen: set[str] = set()
    for part in parts:
        item = (part or "").strip()
        item = item.strip("*•· ").rstrip(".")
        # Aqua/Water/Eau collapse
        low = item.lower()
        if low in {"aqua", "water", "eau", "aqua/water/eau", "aqua / water / eau"}:
            item = "Aqua"
            low = "aqua"
        if not item or len(item) > 60:
            continue
        if _SENTENCE_PUNCT.search(item):
            continue
        key = normalize_inci_token(item)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _is_truncated(items: list[str]) -> bool:
    blob = " ".join(items).lower()
    return any(m in blob for m in _TRUNC_MARKERS)


def _is_marketing_blob(items: list[str]) -> bool:
    if len(items) == 1:
        low = items[0].lower()
        if "key ingredient" in low or "ingredients:" in low and len(low) > 40:
            return True
        if _SENTENCE_PUNCT.search(items[0]):
            return True
    return False


def _dictionary_coverage(items: list[str]) -> float:
    if not items:
        return 0.0
    known = 0
    for item in items:
        tok = normalize_inci_token(item)
        if tok in _KNOWN or any(tok.startswith(k) or k in tok for k in _KNOWN if len(k) > 4):
            known += 1
    return known / len(items)


def _claim_violations(items: list[str], identity: ProductIdentity | None) -> list[str]:
    if identity is None:
        return []
    lows = [normalize_inci_token(i) for i in items]
    joined = " ".join(lows)
    violations: list[str] = []
    for claim in identity.claims or []:
        text = (claim.text or "").lower()
        kind = (claim.kind or "").lower()
        # Headline actives must appear in a full list
        for active, needles in (
            ("salicylic", ("salicylic",)),
            ("niacinamide", ("niacinamide",)),
            ("glycolic", ("glycolic",)),
            ("lactic", ("lactic",)),
            ("hyaluronic", ("hyaluronic", "sodium hyaluronate")),
            ("panthenol", ("panthenol",)),
        ):
            if active in text or any(n in text for n in needles):
                if not any(n in joined for n in needles):
                    violations.append(f"missing_active:{active}")
        if kind == "free_from" or "perfume" in text or "parfum" in text or "fragrance-free" in text or "sans parfum" in text or "non-perfumed" in text:
            if any(f in joined for f in _FRAGRANCE_NEEDLES):
                violations.append("fragrance_present")
        if "silicone" in text:
            if any(s in joined for s in _SILICONE_NEEDLES):
                violations.append("silicone_present")
        if "paraben" in text:
            if any(_PARABEN_RE.search(x) for x in items):
                violations.append("paraben_present")
    return violations


_INGREDIENTS_HEADER = re.compile(
    r"(?i)\b(?:ingredients|inci|composition|formula)\s*[:：]"
)


def _variant_tokens_from_identity(identity: ProductIdentity | None) -> list[str]:
    if identity is None:
        return []
    tokens: list[str] = []
    variant = (getattr(identity, "variant", None) or "").strip()
    if variant:
        tokens.extend(re.split(r"[\s,/|+]+", variant))
    for claim in getattr(identity, "claims", None) or []:
        text = (getattr(claim, "text", None) or "").strip()
        if text:
            tokens.extend(re.split(r"[\s,/|+]+", text))
    # Keep meaningful tokens only.
    out: list[str] = []
    for t in tokens:
        low = t.strip().lower().strip("%")
        if len(low) < 2:
            continue
        if low not in out:
            out.append(low)
    return out


def reject_multi_formula_web_list(
    grounded_text: str,
    *,
    variant_tokens: list[str] | None = None,
) -> tuple[bool, str]:
    """Reject when grounded text shows >1 ingredient list and pack variants do not decide.

    Returns (reject, reason). reject=False means keep / no conflict.
    """
    text = grounded_text or ""
    headers = list(_INGREDIENTS_HEADER.finditer(text))
    if len(headers) < 2:
        return False, ""

    # Split into list regions following each Ingredients: header.
    regions: list[str] = []
    for i, match in enumerate(headers):
        start = match.end()
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        chunk = text[start:end].strip()
        # Preceding ~80 chars for variant context (formula name, %).
        ctx_start = max(0, match.start() - 80)
        ctx = text[ctx_start:match.start()]
        regions.append(f"{ctx}\n{chunk}")

    # Require at least two regions that look like real lists (>=3 tokens).
    real: list[str] = []
    for region in regions:
        items = normalize_inci_items(region)
        if len(items) >= 3:
            real.append(region)
    if len(real) < 2:
        return False, ""

    tokens = [t.lower() for t in (variant_tokens or []) if t and str(t).strip()]
    if not tokens:
        return True, "multi_formula"

    # Variant decides if exactly one real region contains all decisive tokens
    # (or at least one distinctive token that appears in only one region).
    matches = []
    for region in real:
        low = region.lower()
        if any(tok in low for tok in tokens):
            matches.append(region)
    if len(matches) == 1:
        return False, ""
    return True, "multi_formula"


def validate_ingredient_list(
    items: list[str] | str,
    *,
    source: str,
    identity: ProductIdentity | None = None,
    grounded_text: str | None = None,
) -> tuple[bool, str]:
    """Return (ok, reason). source: photo_list | obf | web_search | catalog."""
    raw_list = (
        list(items)
        if not isinstance(items, str)
        else re.split(r"[,;\n]+", items)
    )
    raw_blob = " ".join(str(x) for x in raw_list)
    if _is_truncated([raw_blob] + [str(x) for x in raw_list]):
        return False, "truncated"

    normalized = normalize_inci_items(items)
    src = (source or "").strip().lower()

    if _is_truncated(normalized):
        return False, "truncated"
    if _is_marketing_blob(normalized) or _is_marketing_blob(
        [x.strip() for x in raw_list if str(x).strip()]
    ):
        return False, "marketing_or_key_ingredients"
    if not normalized:
        return False, "empty"

    # FINISH-2: OBF/web accept >=1 (1–4 become partial upstream; >=MIN = full).
    # Catalog rows are curated full lists — require MIN_INGREDIENTS_FOR_VERDICT.
    from lib.services.scan_ingredient_policy import MIN_INGREDIENTS_FOR_VERDICT

    if src in {"obf", "web_search"} and len(normalized) < 1:
        return False, "empty"
    if src == "catalog" and len(normalized) < MIN_INGREDIENTS_FOR_VERDICT:
        return False, "too_few_for_catalog"
    if src == "photo_list" and len(normalized) < 1:
        return False, "empty_photo_list"
    if len(normalized) > 100:
        return False, "too_many"

    if _dictionary_coverage(normalized) < 0.75:
        return False, "dictionary_coverage"

    if src == "web_search" and grounded_text:
        reject, reason = reject_multi_formula_web_list(
            grounded_text,
            variant_tokens=_variant_tokens_from_identity(identity),
        )
        if reject:
            return False, reason

    violations = _claim_violations(normalized, identity)
    if violations:
        if src in {"obf", "web_search", "catalog"}:
            return False, "claim_consistency:" + ",".join(violations)
        # Photo list: girl's pack is truth — log and accept.
        logger.info(
            "scan_list_validator photo claim_violation ignored violations=%s",
            ",".join(violations),
        )

    return True, ""
