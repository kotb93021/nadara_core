"""Resolve cosmetic product ingredients from product name/brand — never invent.

Lookup order:
1) Local Product catalog (if available in the session)
2) Open Beauty Facts open database
3) Gemini + Google Search grounding (only when sources are returned)

If nothing trustworthy is found, return empty ingredients so the API can ask
the user to photograph the INCI list on the back of the package.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any

import httpx
from google import genai
from google.genai import types
from google.genai.types import HttpOptions
from sqlmodel import Session

logger = logging.getLogger(__name__)

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")
_lookup_client = (
    genai.Client(
        api_key=GEMINI_API_KEY,
        http_options=HttpOptions(timeout=45_000),
    )
    if GEMINI_API_KEY
    else None
)

LOOKUP_MODEL = os.environ.get("GEMINI_LOOKUP_MODEL", "gemini-3.1-flash-lite")
OBF_SEARCH_URL = "https://world.openbeautyfacts.org/cgi/search.pl"
OBF_USER_AGENT = "SeraApp/1.0 (nadara; https://github.com/kotb93021/nadara_core)"


@dataclass
class IngredientLookupResult:
    ingredients_text: str
    product_name: str = ""
    brand: str = ""
    source: str = ""  # open_beauty_facts | web_search | local_catalog
    source_label: str = ""
    source_url: str = ""


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _token_overlap_score(query: str, candidate: str) -> float:
    q = set(re.findall(r"[a-z0-9\u0600-\u06ff]+", _normalize(query)))
    c = set(re.findall(r"[a-z0-9\u0600-\u06ff]+", _normalize(candidate)))
    if not q or not c:
        return 0.0
    return len(q & c) / len(q)


def _clean_ingredients(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    # Drop obvious HTML / markdown noise.
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    # Require a plausible INCI-looking list (at least 2 comma-separated parts
    # OR a known primary solvent like Water/Aqua).
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if len(parts) >= 2:
        return ", ".join(parts)
    lower = text.lower()
    if "water" in lower or "aqua" in lower or "eau" in lower:
        return text
    return ""


def _ingredients_quality(ingredients: str) -> float:
    """Tie-breaker for near-equal OBF matches (database quality varies)."""
    text = (ingredients or "").strip()
    if not text:
        return 0.0
    parts = [p.strip() for p in text.split(",") if p.strip()]
    first = (parts[0].lower() if parts else text[:40].lower())
    score = min(len(parts), 40) / 40.0
    if first.startswith(("aqua", "water", "eau")):
        score += 0.35
    # Prefer INCI-style ALL-CAPS / latin lists over prose snippets.
    if sum(1 for p in parts if re.search(r"[A-Za-z]", p)) >= 3:
        score += 0.1
    return score


def lookup_local_catalog(
    session: Session | None,
    product_name: str,
    brand: str = "",
) -> IngredientLookupResult | None:
    """Reserved for when the local Product catalog stores INCI text.

    The current Product model only has name/brand/category (no ingredients
    column), so this step is a no-op until that data exists.
    """
    _ = (session, product_name, brand)
    return None


def lookup_open_beauty_facts(
    product_name: str,
    brand: str = "",
) -> IngredientLookupResult | None:
    name = (product_name or "").strip()
    brand_clean = (brand or "").strip()
    if (not name or name.lower() == "unknown") and (
        not brand_clean or brand_clean.lower() == "unknown"
    ):
        return None

    terms = " ".join(
        part
        for part in (brand_clean if brand_clean.lower() != "unknown" else "", name)
        if part and part.lower() != "unknown"
    ).strip()
    if not terms:
        return None

    params = {
        "search_terms": terms,
        "search_simple": 1,
        "action": "process",
        "json": 1,
        "page_size": 8,
        "fields": "product_name,brands,ingredients_text,ingredients_text_en,code,url",
    }
    headers = {"User-Agent": OBF_USER_AGENT}

    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.get(OBF_SEARCH_URL, params=params, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        logger.warning("Open Beauty Facts lookup failed: %s", exc)
        return None

    products = payload.get("products") or []
    best: dict[str, Any] | None = None
    best_score = 0.0
    name_norm = _normalize(name) if name.lower() != "unknown" else ""
    for item in products:
        if not isinstance(item, dict):
            continue
        ingredients = _clean_ingredients(
            str(item.get("ingredients_text_en") or item.get("ingredients_text") or "")
        )
        if not ingredients:
            continue
        cand_name = _normalize(str(item.get("product_name") or ""))
        cand_brands = _normalize(str(item.get("brands") or ""))
        label = f"{cand_brands} {cand_name}".strip()
        score = _token_overlap_score(terms, label)
        # Prefer stronger brand match when brand was provided.
        if brand_clean and brand_clean.lower() != "unknown":
            if brand_clean.lower() in cand_brands:
                score += 0.2
            else:
                # Wrong brand → almost never accept.
                score -= 0.35
        # Boost near-exact product-name containment either way.
        if name_norm and (name_norm in cand_name or cand_name in name_norm):
            score += 0.25
        quality = _ingredients_quality(ingredients)
        better = score > best_score + 0.02 or (
            abs(score - best_score) <= 0.02
            and best is not None
            and quality > _ingredients_quality(str(best.get("_ingredients") or ""))
        )
        if best is None or better:
            best_score = score
            best = {**item, "_ingredients": ingredients}

    # Require a reasonably confident match so we don't analyze the wrong SKU.
    if best is None or best_score < 0.55:
        return None

    code = str(best.get("code") or "").strip()
    url = str(best.get("url") or "").strip()
    if not url and code:
        url = f"https://world.openbeautyfacts.org/product/{code}"

    return IngredientLookupResult(
        ingredients_text=str(best["_ingredients"]),
        product_name=str(best.get("product_name") or product_name),
        brand=str(best.get("brands") or brand),
        source="open_beauty_facts",
        source_label="Open Beauty Facts",
        source_url=url,
    )


def lookup_via_web_search(
    product_name: str,
    brand: str = "",
) -> IngredientLookupResult | None:
    """Gemini + Google Search grounding. Returns ingredients ONLY when the
    model finds a published INCI list and grounding sources are present.
    Never invents a formula from brand knowledge alone.
    """
    if _lookup_client is None:
        return None

    name = (product_name or "").strip()
    brand_clean = (brand or "").strip()
    if (not name or name.lower() == "unknown") and (
        not brand_clean or brand_clean.lower() == "unknown"
    ):
        return None

    label = " ".join(
        part
        for part in (brand_clean if brand_clean.lower() != "unknown" else "", name)
        if part and part.lower() != "unknown"
    ).strip()

    prompt = f"""You must look up the official/published INCI ingredient list for this cosmetic product using Google Search.

Product label from package photo:
- Brand: {brand_clean or "unknown"}
- Product name: {name or "unknown"}
- Search query hint: {label}

STRICT RULES:
1) ONLY return ingredients if you find them on a real web source (brand site, retailer, INCI database, Open Beauty Facts, etc.).
2) NEVER invent, guess, or reconstruct a typical formula for this brand/category.
3) If you cannot find a published ingredients list with reasonable confidence, set found=false.
4) ingredients must be a comma-separated INCI list (English INCI names preferred).

Return ONLY valid JSON with this exact schema:
{{
  "found": true or false,
  "product_name": "<resolved name or empty>",
  "brand": "<resolved brand or empty>",
  "ingredients": "<comma-separated INCI list or empty>",
  "source_title": "<page title or site name or empty>",
  "source_url": "<https url or empty>"
}}
"""

    try:
        # Note: response_mime_type=json is intentionally omitted — several
        # Gemini builds reject JSON mode when Google Search tools are enabled.
        response = _lookup_client.models.generate_content(
            model=LOOKUP_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())],
            ),
        )
    except Exception as exc:
        logger.warning("Web-search ingredient lookup failed: %s", exc)
        return None

    # Prefer grounded answers — if the model did not actually search/cite,
    # treat as untrusted and discard (prevents silent hallucination).
    grounding = None
    try:
        candidates = getattr(response, "candidates", None) or []
        if candidates:
            grounding = getattr(candidates[0], "grounding_metadata", None)
    except Exception:
        grounding = None

    chunks = getattr(grounding, "grounding_chunks", None) if grounding else None
    if not chunks:
        logger.info("Web-search lookup discarded: no grounding chunks for %s", label)
        return None

    raw_text = (getattr(response, "text", None) or "").strip()
    if not raw_text:
        return None

    try:
        cleaned = raw_text
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            cleaned = cleaned[start : end + 1]
        data = json.loads(cleaned)
    except Exception:
        logger.warning("Web-search lookup returned non-JSON for %s", label)
        return None

    if not isinstance(data, dict) or not data.get("found"):
        return None

    ingredients = _clean_ingredients(str(data.get("ingredients") or ""))
    if not ingredients:
        return None

    source_url = str(data.get("source_url") or "").strip()
    if not source_url.startswith("http"):
        # Fall back to first grounded web URI if model omitted URL.
        try:
            first = chunks[0]
            web = getattr(first, "web", None)
            source_url = str(getattr(web, "uri", "") or "")
        except Exception:
            source_url = ""

    source_title = str(data.get("source_title") or "").strip() or "Web source"

    return IngredientLookupResult(
        ingredients_text=ingredients,
        product_name=str(data.get("product_name") or product_name),
        brand=str(data.get("brand") or brand),
        source="web_search",
        source_label=source_title,
        source_url=source_url,
    )


def resolve_ingredients_by_product_identity(
    product_name: str,
    brand: str = "",
    *,
    session: Session | None = None,
) -> IngredientLookupResult | None:
    """Hybrid resolver: local catalog → Open Beauty Facts → grounded web search."""
    local = lookup_local_catalog(session, product_name, brand)
    if local is not None:
        return local

    obf = lookup_open_beauty_facts(product_name, brand)
    if obf is not None:
        return obf

    return lookup_via_web_search(product_name, brand)
