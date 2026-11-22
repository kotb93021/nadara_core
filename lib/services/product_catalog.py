"""SCAN-1 MAIN Part 2 — product catalog normalization and fuzzy match."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Sequence

try:
    from rapidfuzz import fuzz as _rf_fuzz
except Exception:  # pragma: no cover
    _rf_fuzz = None

_FILLER = frozenset(
    {
        "new",
        "نيو",
        "جديد",
        "ml",
        "g",
        "oz",
        "fl",
        "l",
    }
)

_VARIANT_CONFLICT_TOKENS = frozenset(
    {
        "spf",
        "foaming",
        "hydrating",
        "gel",
        "cream",
        "serum",
        "shampoo",
        "salicylic",
        "glycolic",
        "lactic",
        "hyaluronic",
        "niacinamide",
        "panthenol",
        "aloe",
    }
)


def _strip_tashkeel(text: str) -> str:
    return "".join(
        ch
        for ch in text
        if unicodedata.category(ch) != "Mn"
    )


def _unify_arabic(text: str) -> str:
    table = str.maketrans(
        {
            "أ": "ا",
            "إ": "ا",
            "آ": "ا",
            "ى": "ي",
            "ة": "ه",
        }
    )
    return text.translate(table)


def normalize_token_blob(text: str) -> str:
    raw = _unify_arabic(_strip_tashkeel(unicodedata.normalize("NFKD", text or "")))
    raw = raw.lower()
    raw = re.sub(r"(\d+)\s*%", r"\1pct", raw)
    raw = re.sub(r"\b\d+([.,]\d+)?\s*(ml|g|oz|fl\.?\s*oz)\b", " ", raw)
    raw = re.sub(r"[^a-z0-9\u0600-\u06ff\s]+", " ", raw)
    parts = [p for p in raw.split() if p and p not in _FILLER]
    return " ".join(parts)


@dataclass(frozen=True)
class CatalogKey:
    brand_norm: str
    product_norm: str
    variant_norm: str

    @property
    def tokens(self) -> set[str]:
        blob = f"{self.product_norm} {self.variant_norm}".strip()
        return set(blob.split()) if blob else set()


def normalize_product_key(
    brand: str,
    product: str,
    variant: str = "",
) -> CatalogKey:
    return CatalogKey(
        brand_norm=normalize_token_blob(brand),
        product_norm=normalize_token_blob(product),
        variant_norm=normalize_token_blob(variant),
    )


def _conflict_tokens(key: CatalogKey) -> set[str]:
    out: set[str] = set()
    for tok in key.tokens:
        if tok.isdigit() or tok.endswith("pct") or re.match(r"^\d", tok):
            out.add(tok)
        if tok in _VARIANT_CONFLICT_TOKENS or tok.startswith("spf"):
            out.add(tok)
    return out


def _similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if _rf_fuzz is not None:
        return float(_rf_fuzz.ratio(a, b)) / 100.0
    # Fallback: Jaccard on tokens
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def catalog_keys_match(a: CatalogKey, b: CatalogKey) -> bool:
    """Conservative same-brand fuzzy match. In doubt → False (MISS)."""
    if not a.brand_norm or a.brand_norm != b.brand_norm:
        return False
    ca, cb = _conflict_tokens(a), _conflict_tokens(b)
    # Conflicting variant tokens (present on both sides but disagree)
    if ca and cb:
        # digits/% that differ
        dig_a = {t for t in ca if t.isdigit() or t.endswith("pct") or t.startswith("spf")}
        dig_b = {t for t in cb if t.isdigit() or t.endswith("pct") or t.startswith("spf")}
        if dig_a and dig_b and dig_a != dig_b:
            return False
        actives = _VARIANT_CONFLICT_TOKENS - {"gel", "cream", "serum", "shampoo", "foaming", "hydrating"}
        act_a, act_b = ca & actives, cb & actives
        if act_a and act_b and act_a != act_b:
            return False
    left = f"{a.product_norm} {a.variant_norm}".strip()
    right = f"{b.product_norm} {b.variant_norm}".strip()
    if left == right:
        return True
    return _similarity(left, right) >= 0.85


def inci_set_hash(items: Sequence[str]) -> str:
    norm = sorted({normalize_token_blob(x) for x in items if x})
    blob = "|".join(norm)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def jaccard_inci(a: Sequence[str], b: Sequence[str]) -> float:
    sa = {normalize_token_blob(x) for x in a if x}
    sb = {normalize_token_blob(x) for x in b if x}
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def rank_status(status: str) -> int:
    order = {"verified": 3, "pack_validated": 2, "obf_validated": 1, "conflict": 0}
    return order.get((status or "").lower(), -1)
