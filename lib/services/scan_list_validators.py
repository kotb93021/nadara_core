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


def validate_ingredient_list(
    items: list[str] | str,
    *,
    source: str,
    identity: ProductIdentity | None = None,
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

    if src in {"obf", "web_search", "catalog"} and len(normalized) < 3:
        return False, "too_few_for_obf_or_web"
    if src == "photo_list" and len(normalized) < 1:
        return False, "empty_photo_list"
    if len(normalized) > 100:
        return False, "too_many"

    if _dictionary_coverage(normalized) < 0.75:
        return False, "dictionary_coverage"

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
