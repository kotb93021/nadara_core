"""Resolve cosmetic product ingredients from product name/brand.

Lookup order (SCAN-1 MAIN):
1) Local Product catalog (if available)
2) Open Beauty Facts
3) web_search slot (Gemini + Google Search grounding; kill-switchable)
4) (eval-only) Gemini model_knowledge — OFF for users by default

Printed-info / photo-list rungs live in the scan resolution ladder (caller),
not in this helper. Production never invents INCI from model memory.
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

from lib.services import web_lookup_budget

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

# Future / current web slot — never use these aggregators (owner decision).
SEARCH_BLOCKED_DOMAINS: frozenset[str] = frozenset(
    {
        "inkeedecoder.com",
        "incidecoder.com",
        "skinsort.com",
        "skincarisma.com",
    }
)


@dataclass
class IngredientLookupResult:
    ingredients_text: str
    product_name: str = ""
    brand: str = ""
    source: str = ""  # open_beauty_facts | web_search | estimate | model_knowledge | local_catalog
    source_label: str = ""
    source_url: str = ""
    # PROMPT 50D — real site host from a grounding chunk (web_search only).
    grounding_host: str = ""
    # SCAN-1 FINISH F — raw grounded text for multi-formula checks (web only).
    grounded_text: str = ""
    # FIX-3 estimate rung — high|medium|low (internal only).
    estimate_confidence: str = ""


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _token_overlap_score(query: str, candidate: str) -> float:
    q = set(re.findall(r"[a-z0-9\u0600-\u06ff]+", _normalize(query)))
    c = set(re.findall(r"[a-z0-9\u0600-\u06ff]+", _normalize(candidate)))
    if not q or not c:
        return 0.0
    return len(q & c) / len(q)


def _clean_ingredients(raw: str) -> str:
    from lib.services.scan_list_validators import split_inci_list

    text = (raw or "").strip()
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    parts = split_inci_list(text)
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
    from lib.services.scan_list_validators import split_inci_list

    text = (ingredients or "").strip()
    if not text:
        return 0.0
    parts = split_inci_list(text)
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
    # PROMPT 50D — OCR often repeats the brand inside the name ("Tersus Tersus …").
    if (
        brand_clean
        and brand_clean.lower() != "unknown"
        and name.lower().startswith(brand_clean.lower() + " ")
    ):
        name = name[len(brand_clean) :].strip()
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
    *,
    debug_out: dict[str, Any] | None = None,
) -> IngredientLookupResult | None:
    from lib.services import obf_protection as obf_guard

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
    if debug_out is not None:
        debug_out["query"] = terms

    cache_key = obf_guard.normalize_obf_key(product_name, brand)
    payload = obf_guard.fetch_obf_search(
        url=OBF_SEARCH_URL,
        params=params,
        headers=headers,
        cache_key=cache_key,
    )
    if payload is None:
        if debug_out is not None:
            debug_out["rejected"] = "obf_guard_miss"
        return None

    products = payload.get("products") or []
    if debug_out is not None:
        debug_out["candidate_count"] = len(products)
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

    if debug_out is not None:
        debug_out["best_score"] = round(best_score, 3)

    if best is None or best_score < 0.45:
        if debug_out is not None:
            debug_out["rejected"] = "no_match" if best is None else "score_below_0.45"
        return None

    code = str(best.get("code") or "").strip()
    url = str(best.get("url") or "").strip()
    if not url and code:
        url = f"https://world.openbeautyfacts.org/product/{code}"

    ings = str(best["_ingredients"])
    if debug_out is not None:
        debug_out["ingredient_count"] = len(
            [p for p in ings.split(",") if p.strip()]
        )

    return IngredientLookupResult(
        ingredients_text=ings,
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


_GROUNDING_REDIRECT_HOSTS = ("vertexaisearch.cloud.google.com",)


def _host_of(uri: str) -> str:
    from urllib.parse import urlparse

    try:
        host = (urlparse(uri).hostname or "").lower()
    except Exception:
        return ""
    return host[4:] if host.startswith("www.") else host


def _grounding_chunk_sources(chunks: Any) -> list[tuple[str, str]]:
    """Return [(uri, host)] for every real web grounding chunk.

    Gemini returns ``vertexaisearch.cloud.google.com/grounding-api-redirect``
    URIs; the real site domain is in ``web.title`` (e.g. ``cerave.eg``).
    """
    out: list[tuple[str, str]] = []
    for chunk in chunks or []:
        try:
            web = getattr(chunk, "web", None)
            uri = str(getattr(web, "uri", "") or "").strip()
            if not uri.startswith("http"):
                continue
            host = _host_of(uri)
            if host in _GROUNDING_REDIRECT_HOSTS or not host:
                title = str(getattr(web, "title", "") or "").strip().lower()
                if title.startswith("www."):
                    title = title[4:]
                host = title if ("." in title and " " not in title) else ""
            out.append((uri, host))
        except Exception:
            continue
    return out


def _grounding_chunk_uris(chunks: Any) -> list[str]:
    return [uri for uri, _ in _grounding_chunk_sources(chunks)]


def _norm_token(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def _keep_tokens_present_in(ingredients: str, source_text: str) -> str:
    """Drop any ingredient not literally present in the grounded source text."""
    from lib.services.scan_list_validators import split_inci_list

    src = _norm_token(source_text)
    kept = []
    for token in split_inci_list(ingredients):
        if not token:
            continue
        key = _norm_token(token)
        if key and key in src:
            kept.append(token)
    return ", ".join(kept)


def lookup_via_web_search(
    product_name: str,
    brand: str = "",
    *,
    debug_out: dict[str, Any] | None = None,
) -> IngredientLookupResult | None:
    """Gemini + Google Search in two steps (PROMPT 50D).

    1) Grounded call with a plain question — output-format demands (JSON-only)
       made Gemini skip Google Search entirely (live trace: 0 chunks on every
       product, including NIVEA/CeraVe) and answer from memory.
    2) No-tool extraction from the grounded text only; every kept ingredient
       must literally appear in that grounded text.

    Requires ≥1 real grounding chunk in the raw response; a model-supplied URL
    alone is never enough for ingredients_source=web_search.
    """
    label = _product_label(product_name, brand)
    if not label:
        return None

    queries = [f"{label} ingredients", f"{label} INCI"]

    prompt = (
        f"What is the full published INCI ingredients list of {label}? "
        "Search the web and quote the list exactly as published by the brand "
        "or a retailer. If no full list is published for this exact product, "
        "say so plainly."
    )

    response = _generate_with_retries(
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
        ),
    )
    if response is None:
        if debug_out is not None:
            debug_out.update(
                {
                    "queries": queries,
                    "rejected": "generate_failed",
                    "grounding_chunk_count": 0,
                    "grounding_hosts": [],
                }
            )
        return None

    chunks = None
    try:
        candidates = getattr(response, "candidates", None) or []
        if candidates:
            grounding = getattr(candidates[0], "grounding_metadata", None)
            chunks = getattr(grounding, "grounding_chunks", None) if grounding else None
    except Exception:
        chunks = None

    sources = _grounding_chunk_sources(chunks)
    # SCAN-1: drop aggregator / blocked hosts before accepting a list.
    sources = [
        (uri, host)
        for uri, host in sources
        if host
        and not any(
            host == blocked or host.endswith("." + blocked)
            for blocked in SEARCH_BLOCKED_DOMAINS
        )
    ]
    chunk_hosts = [h for _, h in sources if h]

    if debug_out is not None:
        debug_out.update(
            {
                "queries": queries,
                "grounding_chunk_count": len(sources),
                "grounding_hosts": chunk_hosts,
            }
        )

    # PROMPT 50D — web_search requires real grounding chunks from the raw response.
    if not sources:
        logger.info(
            "Web-search lookup discarded: no grounding chunks for %s", label
        )
        if debug_out is not None:
            debug_out["rejected"] = "no_grounding_chunks"
        return None

    grounded_text = (getattr(response, "text", None) or "").strip()
    if not grounded_text:
        if debug_out is not None:
            debug_out["rejected"] = "empty_grounded_text"
        return None

    extract_prompt = f"""Below is text returned by a web search about the cosmetic product "{label}".

Extract the ingredients list ONLY if the text contains the full published INCI list
for this exact product. Copy ingredient names exactly as written in the text.
Do not add, guess, or complete anything that is not written in the text.
If the text only names a few key ingredients, or says no full list was found,
set found=false.

TEXT:
\"\"\"
{grounded_text[:6000]}
\"\"\"

Return ONLY valid JSON:
{{"found": true or false, "product_name": "<name or empty>", "ingredients": "<comma-separated list or empty>"}}
"""
    extracted = _generate_with_retries(
        contents=extract_prompt,
        config=types.GenerateContentConfig(),
        attempts=2,
    )
    data = _parse_json_object(getattr(extracted, "text", None) or "") if extracted else None
    if not data or not data.get("found"):
        logger.info("Web-search lookup: no full list in grounded text for %s", label)
        if debug_out is not None:
            debug_out["rejected"] = "found_false"
        return None

    ingredients = _clean_ingredients(str(data.get("ingredients") or ""))
    # Honesty: keep only ingredients that literally appear in the grounded text.
    ingredients = _keep_tokens_present_in(ingredients, grounded_text)
    if not ingredients:
        if debug_out is not None:
            debug_out["rejected"] = "empty_ingredients"
        return None

    parts = [p for p in ingredients.split(",") if p.strip()]
    # FINISH-2: keep short lists (1–4) for partial merge; empty only here.
    if len(parts) < 1:
        logger.info("Web-search lookup discarded: empty list for %s", label)
        if debug_out is not None:
            debug_out["rejected"] = "weak_list"
            debug_out["ingredient_count"] = 0
        return None

    source_url, grounding_host = sources[0]
    for uri, host in sources:
        if host:
            source_url, grounding_host = uri, host
            break

    if debug_out is not None:
        debug_out["ingredient_count"] = len(parts)
        debug_out["rejected"] = None

    return IngredientLookupResult(
        ingredients_text=ingredients,
        product_name=str(data.get("product_name") or product_name),
        brand=brand,
        source="web_search",
        source_label=grounding_host or "Web search",
        source_url=source_url,
        grounding_host=grounding_host,
        grounded_text=grounded_text,
    )


def model_knowledge_enabled() -> bool:
    """Eval-only flag. User path uses estimate_enabled() instead (FIX-3)."""
    raw = (os.environ.get("SCAN_MODEL_KNOWLEDGE_ENABLED") or "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def estimate_enabled() -> bool:
    """FIX-3 estimate rung kill switch. Absent = ON."""
    raw = (os.environ.get("SCAN_ESTIMATE_ENABLED") or "").strip().lower()
    if raw in {"0", "false", "no", "off"}:
        return False
    return True


def lookup_via_estimate(
    product_name: str,
    brand: str = "",
    *,
    variant: str = "",
    category: str = "",
    claims: list[str] | None = None,
    debug_out: dict[str, Any] | None = None,
) -> IngredientLookupResult | None:
    """FIX-3 last-rung estimate: one Gemini call, no tools.

    Returns a guessed INCI with confidence high|medium|low. Never write to
    catalog. User-facing presentation is decided by the ladder (high → use
    list; medium/low → pack claims / product-type path).
    """
    from lib.services.scan_list_validators import split_inci_list

    label = _product_label(product_name, brand)
    if not label:
        if debug_out is not None:
            debug_out["attempted"] = False
            debug_out["why"] = "empty_label"
        return None

    name = (product_name or "").strip()
    brand_clean = (brand or "").strip()
    variant_clean = (variant or "").strip()
    category_clean = (category or "").strip()
    claim_bits = [c for c in (claims or []) if (c or "").strip()]
    if debug_out is not None:
        debug_out["attempted"] = True

    prompt = f"""You are helping a skincare app estimate the published INCI list
for one commercial product identified from its front label.

Product:
- Brand: {brand_clean or "unknown"}
- Product name: {name or "unknown"}
- Variant tokens: {variant_clean or "none"}
- Category: {category_clean or "unknown"}
- Pack claims: {"; ".join(claim_bits) if claim_bits else "none"}

TASK:
Give the most likely published INCI ingredients list for this exact product.
Do not pad. Prefer English INCI names.

RULES:
1) If you know the published list for this exact product, return it and set confidence=high.
2) If you are only moderately sure, return your best list and set confidence=medium.
3) If the product is unknown to you, set confidence=low (ingredients may be empty).
4) Do NOT invent a generic category formula when unsure — answer low.
5) Do not add ingredients that are not part of the likely published list.

Return ONLY valid JSON:
{{
  "ingredients": ["INCI", "..."],
  "confidence": "high" or "medium" or "low"
}}
"""

    response = _generate_with_retries(
        contents=prompt,
        config=types.GenerateContentConfig(),
        attempts=2,
    )
    if response is None:
        if debug_out is not None:
            debug_out["refusal_or_parse"] = "generate_failed"
        return None

    raw_text = getattr(response, "text", None) or ""
    data = _parse_json_object(raw_text)
    if not data:
        if debug_out is not None:
            snippet = (raw_text or "").strip().replace("\n", " ")[:150]
            debug_out["refusal_or_parse"] = snippet or "unparseable"
        return None

    confidence = str(data.get("confidence") or "").strip().lower()
    if confidence not in {"high", "medium", "low"}:
        confidence = "low"

    raw_ings = data.get("ingredients")
    if isinstance(raw_ings, list):
        ingredients = _clean_ingredients(", ".join(str(x) for x in raw_ings))
    else:
        ingredients = _clean_ingredients(str(raw_ings or ""))
    parts = split_inci_list(ingredients) if ingredients else []

    if debug_out is not None:
        debug_out["ingredient_count"] = len(parts)
        debug_out["confidence"] = confidence
        debug_out["refusal_or_parse"] = None

    return IngredientLookupResult(
        ingredients_text=", ".join(parts) if parts else "",
        product_name=name,
        brand=brand_clean,
        source="estimate",
        source_label="estimate",
        source_url="",
        estimate_confidence=confidence,
    )


def lookup_via_model_knowledge(
    product_name: str,
    brand: str = "",
    *,
    debug_out: dict[str, Any] | None = None,
) -> IngredientLookupResult | None:
    """Eval-only offline compare (SCAN_MODEL_KNOWLEDGE_ENABLED). Not on user ladder."""
    from lib.services.scan_list_validators import split_inci_list

    label = _product_label(product_name, brand)
    if not label:
        if debug_out is not None:
            debug_out["attempted"] = False
            debug_out["why"] = "empty_label"
        return None

    name = (product_name or "").strip()
    brand_clean = (brand or "").strip()
    if debug_out is not None:
        debug_out["attempted"] = True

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
        if debug_out is not None:
            debug_out["refusal_or_parse"] = "generate_failed"
        return None

    raw_text = getattr(response, "text", None) or ""
    data = _parse_json_object(raw_text)
    if not data or not data.get("found"):
        if debug_out is not None:
            snippet = (raw_text or "").strip().replace("\n", " ")[:150]
            debug_out["refusal_or_parse"] = snippet or "found_false_or_unparseable"
        return None

    confidence = str(data.get("confidence") or "").strip().lower()
    ingredients = _clean_ingredients(str(data.get("ingredients") or ""))
    if not ingredients:
        if debug_out is not None:
            debug_out["refusal_or_parse"] = "empty_ingredients"
        return None
    parts = split_inci_list(ingredients)
    # Require a reasonably complete list; reject tiny/low-confidence guesses.
    if len(parts) < 4:
        if debug_out is not None:
            debug_out["ingredient_count"] = len(parts)
            debug_out["refusal_or_parse"] = "weak_list"
        return None
    if confidence == "low" and len(parts) < 8:
        if debug_out is not None:
            debug_out["ingredient_count"] = len(parts)
            debug_out["refusal_or_parse"] = "low_confidence_short"
        return None

    if debug_out is not None:
        debug_out["ingredient_count"] = len(parts)
        debug_out["refusal_or_parse"] = None

    return IngredientLookupResult(
        ingredients_text=ingredients,
        product_name=str(data.get("product_name") or product_name),
        brand=str(data.get("brand") or brand),
        source="model_knowledge",
        source_label="Ciloria product database",
        source_url="",
        estimate_confidence=confidence,
    )


def resolve_ingredients_by_product_identity(
    product_name: str,
    brand: str = "",
    *,
    session: Session | None = None,
    debug_steps: list[dict[str, Any]] | None = None,
    user_id: int | None = None,
    allow_model_knowledge: bool = False,
    identity: Any | None = None,
) -> IngredientLookupResult | None:
    """Hybrid resolver: catalog → OBF → web_search slot → (eval-only) model_knowledge.

    When ``identity`` is a ProductIdentity, delegates to the SCAN-1 ladder
    (photo list / printed info included). Otherwise keeps the classic
    name/brand path for older call sites and tests.

    Production never calls model_knowledge unless SCAN_MODEL_KNOWLEDGE_ENABLED
    is on. Offline eval may pass allow_model_knowledge=True.

    debug_steps: when provided (dev/eval only), append step hit/miss dicts.
    Never includes image bytes or user PII beyond the product label already used.
    """
    if identity is not None:
        from lib.services.scan_resolution import resolve_ingredients as ladder_resolve

        result = ladder_resolve(
            identity,
            session=session,
            user_id=user_id,
            allow_model_knowledge=allow_model_knowledge,
        )
        if debug_steps is not None:
            step = {
                "step": "ladder",
                "layer": result.layer,
                "basis": result.ingredient_basis,
                "result": "hit"
                if (result.ingredients_text or "").strip()
                or result.ingredient_basis
                in {"estimated", "estimated_low"}
                else "miss",
            }
            if result.warnings:
                step["warnings"] = list(result.warnings)
            if result.estimate_confidence:
                step["estimate_confidence"] = result.estimate_confidence
            debug_steps.append(step)
        # FIX-3: estimated_low may have an empty list but still counts as a hit
        # so main can build a product-type report (never identity_only).
        if not (result.ingredients_text or "").strip():
            if result.ingredient_basis not in {"estimated", "estimated_low"}:
                return None
        return IngredientLookupResult(
            ingredients_text=result.ingredients_text or "",
            product_name=getattr(identity, "product_name", "") or product_name,
            brand=getattr(identity, "brand_name", "") or brand,
            source=result.source or result.layer,
            source_label=result.layer,
            grounding_host="web"
            if result.layer in {"web_existing", "web_search"}
            else "",
            estimate_confidence=result.estimate_confidence or "",
        )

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
    obf_dbg: dict[str, Any] = {}
    if force_obf_miss:
        _note("open_beauty_facts", "skipped", reason="SCAN_EVAL_FORCE_OBF_MISS")
        obf = None
    else:
        obf = lookup_open_beauty_facts(product_name, brand, debug_out=obf_dbg)
    if obf is not None:
        obf_dbg["ingredient_count"] = len(
            [p for p in (obf.ingredients_text or "").split(",") if p.strip()]
        )
        _note("open_beauty_facts", "hit", **obf_dbg)
        return obf
    if not force_obf_miss:
        _note("open_beauty_facts", "miss", **obf_dbg)

    if not web_lookup_budget.web_lookup_enabled():
        _note("web_search", "skipped", reason="disabled")
    elif not web_lookup_budget.try_consume(user_id):
        _note("web_search", "skipped", reason="daily_cap")
    else:
        web_dbg: dict[str, Any] = {}
        web = lookup_via_web_search(product_name, brand, debug_out=web_dbg)
        if web is not None:
            web_dbg.setdefault(
                "ingredient_count",
                len([p for p in (web.ingredients_text or "").split(",") if p.strip()]),
            )
            _note("web_search", "hit", **web_dbg)
            return web
        _note("web_search", "miss", **web_dbg)

    # SCAN-1 Decision 1: model_knowledge stays in code but is OFF for users.
    if not (allow_model_knowledge or model_knowledge_enabled()):
        _note("model_knowledge", "skipped", reason="disabled")
        return None

    knowledge_dbg: dict[str, Any] = {}
    knowledge = lookup_via_model_knowledge(
        product_name, brand, debug_out=knowledge_dbg
    )
    if knowledge is not None:
        knowledge_dbg.setdefault(
            "ingredient_count",
            len(
                [
                    p
                    for p in (knowledge.ingredients_text or "").split(",")
                    if p.strip()
                ]
            ),
        )
        _note("model_knowledge", "hit", **knowledge_dbg)
        return knowledge
    _note("model_knowledge", "miss", **knowledge_dbg)
    return None
