"""Resolve cosmetic product ingredients from product name/brand.

Lookup order:
1) Local Product catalog (if available)
2) Open Beauty Facts
3) Gemini + Google Search grounding (with retries on 429)
4) Gemini knowledge fallback for well-known commercial products

The goal is to return a usable INCI list for front-of-pack photos whenever
the product can be identified — not to bounce the user with a hard error
when Google/public sources have the list.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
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
        http_options=HttpOptions(timeout=60_000),
    )
    if GEMINI_API_KEY
    else None
)

# Lite-first for cost; optional override via GEMINI_LOOKUP_MODEL.
# Local catalog + Open Beauty Facts still run before any Gemini call.
LOOKUP_MODELS = [
    m
    for m in (
        os.environ.get("GEMINI_LOOKUP_MODEL"),
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash",
    )
    if m
]
# Deduplicate while preserving order.
_seen: set[str] = set()
LOOKUP_MODELS = [m for m in LOOKUP_MODELS if not (m in _seen or _seen.add(m))]

OBF_SEARCH_URL = "https://world.openbeautyfacts.org/cgi/search.pl"
OBF_USER_AGENT = "CiloriaApp/1.0 (nadara; https://github.com/kotb93021/nadara_core)"


@dataclass
class IngredientLookupResult:
    ingredients_text: str
    product_name: str = ""
    brand: str = ""
    source: str = ""  # open_beauty_facts | web_search | model_knowledge | local_catalog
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
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if len(parts) >= 2:
        return ", ".join(parts)
    lower = text.lower()
    if "water" in lower or "aqua" in lower or "eau" in lower:
        return text
    return ""


def usable_inci_from_photo(raw: str) -> str:
    """PROMPT 50 — accept only INCI-like OCR text; reject marketing claims.

    Front-of-pack slogans must not block the name-lookup path.
    """
    cleaned = _clean_ingredients(raw)
    if not cleaned:
        return ""
    # Single-token / slogan leftovers after clean still fail quality.
    if _ingredients_quality(cleaned) < 0.15:
        return ""
    return cleaned


def _ingredients_quality(ingredients: str) -> float:
    text = (ingredients or "").strip()
    if not text:
        return 0.0
    parts = [p.strip() for p in text.split(",") if p.strip()]
    first = (parts[0].lower() if parts else text[:40].lower())
    score = min(len(parts), 40) / 40.0
    if first.startswith(("aqua", "water", "eau")):
        score += 0.35
    if sum(1 for p in parts if re.search(r"[A-Za-z]", p)) >= 3:
        score += 0.1
    return score


def _product_label(product_name: str, brand: str = "") -> str:
    name = (product_name or "").strip()
    brand_clean = (brand or "").strip()
    return " ".join(
        part
        for part in (
            brand_clean if brand_clean.lower() != "unknown" else "",
            name if name.lower() != "unknown" else "",
        )
        if part
    ).strip()


def _parse_json_object(raw_text: str) -> dict[str, Any] | None:
    cleaned = (raw_text or "").strip()
    if not cleaned:
        return None
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        cleaned = cleaned[start : end + 1]
    try:
        data = json.loads(cleaned)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _is_quota_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return "429" in text or "resource_exhausted" in text or "quota" in text


def lookup_local_catalog(
    session: Session | None,
    product_name: str,
    brand: str = "",
) -> IngredientLookupResult | None:
    """Reserved for when the local Product catalog stores INCI text."""
    _ = (session, product_name, brand)
    return None


def lookup_open_beauty_facts(
    product_name: str,
    brand: str = "",
) -> IngredientLookupResult | None:
    terms = _product_label(product_name, brand)
    if not terms:
        return None

    name = (product_name or "").strip()
    brand_clean = (brand or "").strip()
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
    name_norm = _normalize(name) if name and name.lower() != "unknown" else ""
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
        if brand_clean and brand_clean.lower() != "unknown":
            if brand_clean.lower() in cand_brands:
                score += 0.2
            else:
                score -= 0.35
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

    if best is None or best_score < 0.45:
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


def _generate_with_retries(
    *,
    contents: str | list[Any],
    config: types.GenerateContentConfig,
    models: list[str] | None = None,
    attempts: int = 3,
) -> Any | None:
    if _lookup_client is None:
        return None
    model_list = models or LOOKUP_MODELS
    last_exc: Exception | None = None
    for model in model_list:
        for attempt in range(attempts):
            try:
                response = _lookup_client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config,
                )
                meta = getattr(response, "usage_metadata", None)
                if meta is not None:
                    prompt_tokens = getattr(meta, "prompt_token_count", None)
                    candidate_tokens = getattr(
                        meta, "candidates_token_count", None
                    )
                    total_tokens = getattr(meta, "total_token_count", None)
                    cached_tokens = getattr(
                        meta, "cached_content_token_count", None
                    )
                    logger.info(
                        "[gemini_usage] op=ingredient_lookup model=%s "
                        "prompt_tokens=%s candidates_tokens=%s "
                        "total_tokens=%s cached_tokens=%s",
                        model,
                        prompt_tokens,
                        candidate_tokens,
                        total_tokens,
                        cached_tokens,
                    )
                return response
            except Exception as exc:
                last_exc = exc
                if _is_quota_error(exc) and attempt < attempts - 1:
                    sleep_s = 1.5 * (attempt + 1)
                    logger.warning(
                        "Lookup model %s quota hit (attempt %s); retry in %.1fs",
                        model,
                        attempt + 1,
                        sleep_s,
                    )
                    time.sleep(sleep_s)
                    continue
                logger.warning("Lookup model %s failed: %s", model, exc)
                break
    if last_exc is not None:
        logger.warning("All lookup model attempts failed: %s", last_exc)
    return None


def lookup_via_web_search(
    product_name: str,
    brand: str = "",
) -> IngredientLookupResult | None:
    """Gemini + Google Search. Accepts grounded results; also accepts a strong
    INCI list with a source URL when grounding metadata is missing."""
    label = _product_label(product_name, brand)
    if not label:
        return None

    name = (product_name or "").strip()
    brand_clean = (brand or "").strip()

    prompt = f"""Search the web for the published INCI / ingredients list of this cosmetic product.

Product from package photo:
- Brand: {brand_clean or "unknown"}
- Product name: {name or "unknown"}
- Search queries to try: "{label} ingredients", "{label} INCI", "{label} ingredients list"

RULES:
1) Prefer brand site, Sephora, Ulta, Cult Beauty, Lookfantastic, INCIDecoder, Open Beauty Facts, or retailer pages.
2) Return the full comma-separated INCI list when found.
3) Do NOT invent a generic category formula. Only return a list for THIS named product.
4) If multiple variants exist, pick the closest match to the product name.
5) If you find the list, set found=true even if the page is a retailer reprint of the label.

Return ONLY valid JSON:
{{
  "found": true or false,
  "product_name": "<resolved name or empty>",
  "brand": "<resolved brand or empty>",
  "ingredients": "<comma-separated INCI list or empty>",
  "source_title": "<page title or site name or empty>",
  "source_url": "<https url or empty>"
}}
"""

    response = _generate_with_retries(
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
        ),
    )
    if response is None:
        return None

    grounding = None
    chunks = None
    try:
        candidates = getattr(response, "candidates", None) or []
        if candidates:
            grounding = getattr(candidates[0], "grounding_metadata", None)
            chunks = getattr(grounding, "grounding_chunks", None) if grounding else None
    except Exception:
        chunks = None

    data = _parse_json_object(getattr(response, "text", None) or "")
    if not data or not data.get("found"):
        logger.info("Web-search lookup: model returned found=false for %s", label)
        return None

    ingredients = _clean_ingredients(str(data.get("ingredients") or ""))
    if not ingredients:
        return None

    # PROMPT 50C — web_search requires at least one grounding URL (host stored).
    parts = [p for p in ingredients.split(",") if p.strip()]
    source_url = str(data.get("source_url") or "").strip()
    if not source_url.startswith("http") and chunks:
        try:
            first = chunks[0]
            web = getattr(first, "web", None)
            source_url = str(getattr(web, "uri", "") or "")
        except Exception:
            source_url = ""

    if not source_url.startswith("http"):
        logger.info(
            "Web-search lookup discarded: no grounding URL for %s", label
        )
        return None
    if len(parts) < 4:
        logger.info("Web-search lookup discarded: weak list for %s", label)
        return None

    source_title = str(data.get("source_title") or "").strip() or "Web search"

    return IngredientLookupResult(
        ingredients_text=ingredients,
        product_name=str(data.get("product_name") or product_name),
        brand=str(data.get("brand") or brand),
        source="web_search",
        source_label=source_title,
        source_url=source_url,
    )


def lookup_via_model_knowledge(
    product_name: str,
    brand: str = "",
) -> IngredientLookupResult | None:
    """Last-resort: ask Gemini for the known published INCI of a commercial SKU.

    Used when Open Beauty Facts + Google Search (or search quota) fail. Still
    refuses generic invented formulas for unknown products.
    """
    label = _product_label(product_name, brand)
    if not label:
        return None

    name = (product_name or "").strip()
    brand_clean = (brand or "").strip()

    prompt = f"""You are helping a skincare app recover the published INCI ingredient list
for a commercial product identified from its front label photo.

Product:
- Brand: {brand_clean or "unknown"}
- Product name: {name or "unknown"}

TASK:
Return the standard, publicly known ingredients list for this exact product
(the list printed on the package / commonly republished by retailers).

RULES:
1) If you know the published list for this named product, return it fully (comma-separated INCI).
2) Do NOT invent a typical formula for the category (e.g. "a generic niacinamide serum").
3) If you are unsure of the exact product or list, set found=false.
4) Prefer English INCI names.

Return ONLY valid JSON:
{{
  "found": true or false,
  "product_name": "<resolved name or empty>",
  "brand": "<resolved brand or empty>",
  "ingredients": "<comma-separated INCI list or empty>",
  "confidence": "high" or "medium" or "low"
}}
"""

    response = _generate_with_retries(
        contents=prompt,
        config=types.GenerateContentConfig(),
        attempts=3,
    )
    if response is None:
        return None

    data = _parse_json_object(getattr(response, "text", None) or "")
    if not data or not data.get("found"):
        return None

    confidence = str(data.get("confidence") or "").strip().lower()
    ingredients = _clean_ingredients(str(data.get("ingredients") or ""))
    if not ingredients:
        return None
    parts = [p for p in ingredients.split(",") if p.strip()]
    # Require a reasonably complete list; reject tiny/low-confidence guesses.
    if len(parts) < 4:
        return None
    if confidence == "low" and len(parts) < 8:
        return None

    return IngredientLookupResult(
        ingredients_text=ingredients,
        product_name=str(data.get("product_name") or product_name),
        brand=str(data.get("brand") or brand),
        source="model_knowledge",
        source_label="Ciloria product database",
        source_url="",
    )


def resolve_ingredients_by_product_identity(
    product_name: str,
    brand: str = "",
    *,
    session: Session | None = None,
    debug_steps: list[dict[str, Any]] | None = None,
) -> IngredientLookupResult | None:
    """Hybrid resolver: catalog → OBF → web search → model knowledge.

    debug_steps: when provided (dev/eval only), append step hit/miss dicts.
    Never includes image bytes or user PII beyond the product label already used.
    """

    def _note(step: str, result: str, **extra: Any) -> None:
        if debug_steps is None:
            return
        row = {"step": step, "result": result}
        row.update(extra)
        debug_steps.append(row)

    local = lookup_local_catalog(session, product_name, brand)
    if local is not None:
        _note("local_catalog", "hit", source=local.source)
        return local
    _note("local_catalog", "miss")

    # Dev/eval only: force OBF miss to measure web-search / model cost paths.
    force_obf_miss = (os.environ.get("SCAN_EVAL_FORCE_OBF_MISS") or "").strip() in {
        "1",
        "true",
        "yes",
    }
    if force_obf_miss:
        _note("open_beauty_facts", "skipped", reason="SCAN_EVAL_FORCE_OBF_MISS")
        obf = None
    else:
        obf = lookup_open_beauty_facts(product_name, brand)
    if obf is not None:
        _note(
            "open_beauty_facts",
            "hit",
            ingredient_count=len(
                [p for p in (obf.ingredients_text or "").split(",") if p.strip()]
            ),
        )
        return obf
    if not force_obf_miss:
        _note("open_beauty_facts", "miss")

    web = lookup_via_web_search(product_name, brand)
    if web is not None:
        _note(
            "web_search",
            "hit",
            ingredient_count=len(
                [p for p in (web.ingredients_text or "").split(",") if p.strip()]
            ),
        )
        return web
    _note("web_search", "miss")

    knowledge = lookup_via_model_knowledge(product_name, brand)
    if knowledge is not None:
        _note(
            "model_knowledge",
            "hit",
            ingredient_count=len(
                [
                    p
                    for p in (knowledge.ingredients_text or "").split(",")
                    if p.strip()
                ]
            ),
        )
        return knowledge
    _note("model_knowledge", "miss")
    return None
