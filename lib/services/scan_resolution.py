"""SCAN-1 MAIN Part 3 — resolve_ingredients ladder (no back-label requests)."""

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any

from sqlmodel import Session, select

from lib.services import web_lookup_budget
from lib.services.barcode_ean import is_valid_ean13
from lib.services.ingredient_lookup_service import (
    IngredientLookupResult,
    estimate_enabled,
    lookup_open_beauty_facts,
    lookup_via_estimate,
    lookup_via_web_search,
)
from lib.services.product_catalog import (
    catalog_keys_match,
    inci_set_hash,
    jaccard_inci,
    normalize_product_key,
    rank_status,
)
from lib.services.product_identity import ProductClaim, ProductIdentity
from lib.services.scan_ingredient_policy import MIN_INGREDIENTS_FOR_VERDICT
from lib.services.scan_list_validators import (
    ingredient_list_warnings,
    normalize_inci_items,
    validate_ingredient_list,
)
from lib.services.sensitivity_triggers import (
    TRIGGER_CODE_TO_NAMES,
    normalize_inci_token,
)

logger = logging.getLogger(__name__)

DEFAULT_BUDGET_SECONDS = 6.0


@dataclass
class ResolutionResult:
    ingredients_text: str = ""
    ingredient_basis: str = "none"  # full | partial | none | estimated | estimated_low
    layer: str = "none"  # catalog|obf|photo_list|printed_info|web_existing|estimate|none
    source: str = ""
    catalog_id: int | None = None
    calls: list[dict[str, Any]] = field(default_factory=list)
    traces: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    estimate_confidence: str = ""


def _budget_seconds() -> float:
    raw = (os.environ.get("SCAN_RESOLUTION_BUDGET_SECONDS") or "").strip()
    try:
        return max(1.0, float(raw)) if raw else DEFAULT_BUDGET_SECONDS
    except ValueError:
        return DEFAULT_BUDGET_SECONDS


def _dict_map_printed(text: str) -> str | None:
    raw = (text or "").strip()
    if not raw:
        return None
    low = raw.lower()
    tok = normalize_inci_token(raw)
    if not tok and not low:
        return None
    # Abbreviation used on packs: "2% SA" / "SA"
    if re.search(r"(?i)(?<![a-z])sa(?![a-z])", raw) or "salicylic" in low:
        return "Salicylic Acid"
    # Direct dictionary hits via trigger names + simple oils / actives
    known = {
        "niacinamide": "Niacinamide",
        "salicylic acid": "Salicylic Acid",
        "salicylic": "Salicylic Acid",
        "glycolic acid": "Glycolic Acid",
        "glycolic": "Glycolic Acid",
        "lactic acid": "Lactic Acid",
        "lactic": "Lactic Acid",
        "hyaluronic acid": "Hyaluronic Acid",
        "hyaluronic": "Hyaluronic Acid",
        "sodium hyaluronate": "Sodium Hyaluronate",
        "panthenol": "Panthenol",
        "pro-vitamin b5": "Panthenol",
        "provitamin b5": "Panthenol",
        "vitamin b5": "Panthenol",
        "allantoin": "Allantoin",
        "allantion": "Allantoin",  # common pack typo
        "glycerin": "Glycerin",
        "coconut oil": "Cocos Nucifera Oil",
        "cocos nucifera oil": "Cocos Nucifera Oil",
        "cyperus": "Cyperus Esculentus Oil",
        "keratin": "Keratin",
        "aloe vera": "Aloe Barbadensis Leaf Juice",
        "aloe": "Aloe Barbadensis Leaf Juice",
    }
    for needle, canon in known.items():
        if needle in tok or needle in low:
            return canon
    for names in TRIGGER_CODE_TO_NAMES.values():
        for n in names:
            if normalize_inci_token(n) == tok:
                return n
    return None


def _lookup_catalog(
    session: Session | None,
    identity: ProductIdentity,
) -> ResolutionResult | None:
    if session is None:
        return None
    from models import ProductCatalogEntry

    barcode = (identity.barcode_digits or "").strip()
    if barcode and is_valid_ean13(barcode):
        row = session.exec(
            select(ProductCatalogEntry).where(ProductCatalogEntry.barcode == barcode)
        ).first()
        if row and row.inci_list:
            text = ", ".join(row.inci_list)
            return ResolutionResult(
                ingredients_text=text,
                ingredient_basis="full",
                layer="catalog",
                source="local_catalog",
                catalog_id=row.id,
                traces=[{"item": x, "via": "catalog"} for x in row.inci_list],
            )

    key = normalize_product_key(
        identity.brand_name, identity.product_name, identity.variant
    )
    if not key.brand_norm and not key.product_norm:
        return None
    candidates = list(
        session.exec(
            select(ProductCatalogEntry).where(
                ProductCatalogEntry.brand_norm == key.brand_norm
            )
        ).all()
    ) if key.brand_norm else []
    # Name-only when brand missing: stricter — exact product_norm only
    if not key.brand_norm and key.product_norm:
        candidates = list(
            session.exec(
                select(ProductCatalogEntry).where(
                    ProductCatalogEntry.product_norm == key.product_norm
                )
            ).all()
        )
    scored: list[tuple[int, Any]] = []
    for row in candidates:
        other = normalize_product_key(row.brand_norm, row.product_norm, row.variant_norm)
        # Keys already normalized — rebuild with display for conflict tokens
        other = normalize_product_key(
            row.display_brand or row.brand_norm,
            row.display_name or row.product_norm,
            row.variant_norm,
        )
        probe = normalize_product_key(
            identity.brand_name or row.display_brand,
            identity.product_name,
            identity.variant,
        )
        if key.brand_norm and not catalog_keys_match(probe, other):
            continue
        if not key.brand_norm and probe.product_norm != row.product_norm:
            continue
        if row.category and identity.product_category:
            # compatible when equal or either unknown
            if (
                row.category != identity.product_category
                and identity.product_category not in {"other", None}
            ):
                continue
        scored.append((rank_status(row.status), row))
    if not scored:
        return None
    scored.sort(key=lambda t: t[0], reverse=True)
    row = scored[0][1]
    if not row.inci_list:
        return None
    text = ", ".join(row.inci_list)
    return ResolutionResult(
        ingredients_text=text,
        ingredient_basis="full",
        layer="catalog",
        source="local_catalog",
        catalog_id=row.id,
        traces=[{"item": x, "via": "catalog"} for x in row.inci_list],
    )


def _printed_info(identity: ProductIdentity) -> ResolutionResult | None:
    """Build a partial set from claims + variant tokens + single-ingredient pack name.

    Never invent; unknown terms dropped. Partial sets are never catalogued.
    """
    items: list[str] = []
    traces: list[dict[str, str]] = []

    def _add_from_text(text: str, *, via: str) -> None:
        mapped = _dict_map_printed(text)
        if mapped and mapped not in items:
            items.append(mapped)
            traces.append({"item": mapped, "via": via})
        elif not mapped and (text or "").strip():
            logger.info("printed_info dropped unknown term")

    for claim in identity.claims or []:
        kind = (claim.kind or "").lower()
        text = (claim.text or "").strip()
        if not text:
            continue
        if kind == "free_from":
            continue  # never become ingredients
        if kind in {"active", "percentage", "other"}:
            _add_from_text(text, via="printed_text")
            for part in re.split(r"[+,;/]| with | and ", text, flags=re.I):
                part = part.strip()
                if part and part.lower() != text.lower():
                    _add_from_text(part, via="printed_text")

    # Variant tokens (e.g. "10% glycolic acid + 5% lactic acid")
    variant = (identity.variant or "").strip()
    if variant:
        for part in re.split(r"[+,;/]| and ", variant, flags=re.I):
            part = part.strip()
            if part:
                _add_from_text(part, via="printed_variant")

    # FIX-3: actives named on the pack product name (not only oils).
    name = (identity.product_name or "").strip()
    if name:
        _add_from_text(name, via="printed_name")
        # Also split multi-active names: "Salicylic Acid cleanser with Niacinamide"
        for part in re.split(r"[+,;/]| with | and ", name, flags=re.I):
            part = part.strip()
            if part and part.lower() != name.lower():
                _add_from_text(part, via="printed_name")

    items = normalize_inci_items(items)
    if not items:
        return None
    return ResolutionResult(
        ingredients_text=", ".join(items),
        ingredient_basis="partial",
        layer="printed_info",
        source="printed_info",
        traces=traces,
    )


def _merge_lookup_with_printed(
    items: list[str],
    identity: ProductIdentity,
    *,
    layer: str,
    source: str,
    calls: list[dict[str, Any]],
) -> ResolutionResult:
    """Partial OBF/web list (1–4) merged with printed-info claims; never invent."""
    merged = list(items)
    traces: list[dict[str, str]] = [{"item": x, "via": layer} for x in items]
    printed = _printed_info(identity)
    if printed and printed.ingredients_text:
        for part in normalize_inci_items(printed.ingredients_text):
            key = normalize_inci_token(part)
            existing = {normalize_inci_token(x) for x in merged}
            if key and key not in existing:
                merged.append(part)
                traces.append({"item": part, "via": "printed_merge"})
    merged = normalize_inci_items(merged)
    return ResolutionResult(
        ingredients_text=", ".join(merged),
        ingredient_basis="partial",
        layer=layer,
        source=source,
        calls=calls,
        traces=traces,
    )


def store_pack_validated(
    session: Session | None,
    identity: ProductIdentity,
    items: list[str],
) -> int | None:
    """Store a full photo list (never partial). Returns catalog id."""
    if session is None or not items:
        return None
    from datetime import datetime

    from models import ProductCatalogEntry, ScanConflict

    key = normalize_product_key(
        identity.brand_name, identity.product_name, identity.variant
    )
    if not key.brand_norm or not key.product_norm:
        return None
    new_hash = inci_set_hash(items)
    existing = list(
        session.exec(
            select(ProductCatalogEntry).where(
                ProductCatalogEntry.brand_norm == key.brand_norm
            )
        ).all()
    )
    for row in existing:
        other = normalize_product_key(
            row.display_brand or row.brand_norm,
            row.display_name or row.product_norm,
            row.variant_norm,
        )
        if not catalog_keys_match(
            normalize_product_key(
                identity.brand_name, identity.product_name, identity.variant
            ),
            other,
        ):
            continue
        jac = jaccard_inci(items, row.inci_list or [])
        if jac >= 0.95:
            row.confirmations = int(row.confirmations or 0) + 1
            if row.confirmations >= 2:
                row.status = "verified"
            row.last_confirmed_at = datetime.utcnow()
            row.updated_at = datetime.utcnow()
            if identity.barcode_digits and is_valid_ean13(identity.barcode_digits):
                row.barcode = identity.barcode_digits
            session.add(row)
            session.commit()
            session.refresh(row)
            return row.id
        if jac < 0.70:
            row.status = "conflict"
            session.add(row)
            session.add(
                ScanConflict(
                    catalog_id=row.id,
                    brand_norm=key.brand_norm,
                    product_norm=key.product_norm,
                    jaccard=jac,
                    note="pack_vs_existing",
                )
            )
            session.commit()
            return row.id
    row = ProductCatalogEntry(
        brand_norm=key.brand_norm,
        product_norm=key.product_norm,
        variant_norm=key.variant_norm,
        display_brand=identity.brand_name,
        display_name=identity.product_name,
        category=identity.product_category,
        category_source=identity.category_source,
        barcode=identity.barcode_digits
        if identity.barcode_digits and is_valid_ean13(identity.barcode_digits)
        else None,
        inci_list=list(items),
        inci_set_hash=new_hash,
        source_type="photo_list",
        status="pack_validated",
        confirmations=1,
        last_confirmed_at=datetime.utcnow(),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row.id


def _warn_for(
    items: list[str],
    *,
    source: str,
    identity: ProductIdentity | None,
    grounded_text: str | None = None,
) -> list[str]:
    return ingredient_list_warnings(
        items, source=source, identity=identity, grounded_text=grounded_text
    )


def resolve_ingredients(
    identity: ProductIdentity,
    *,
    session: Session | None = None,
    country: str = "",
    language: str = "ar",
    user_id: int | None = None,
    allow_model_knowledge: bool = False,
) -> ResolutionResult:
    """catalog → OBF → web → photo list → printed info → estimate.

    ``allow_model_knowledge`` is ignored on the user ladder (FIX-3: estimate instead).
    """
    _ = (country, language, allow_model_knowledge)
    deadline = time.monotonic() + _budget_seconds()
    calls: list[dict[str, Any]] = []

    # 1) catalog
    hit = _lookup_catalog(session, identity)
    if hit:
        hit.calls = calls
        return hit

    # 2) OBF (within budget)
    if time.monotonic() < deadline:
        t0 = time.perf_counter()
        obf = lookup_open_beauty_facts(
            identity.product_name, identity.brand_name
        )
        calls.append(
            {
                "provider": "obf",
                "purpose": "ingredient_list",
                "model": "",
                "tokens_in": 0,
                "tokens_out": 0,
                "latency_ms": int((time.perf_counter() - t0) * 1000),
            }
        )
        if obf and obf.ingredients_text:
            items = normalize_inci_items(obf.ingredients_text)
            ok, _reason = validate_ingredient_list(
                items, source="obf", identity=None
            )
            if ok:
                warns = _warn_for(items, source="obf", identity=identity)
                if len(items) >= MIN_INGREDIENTS_FOR_VERDICT:
                    return ResolutionResult(
                        ingredients_text=", ".join(items),
                        ingredient_basis="full",
                        layer="obf",
                        source="open_beauty_facts",
                        calls=calls,
                        traces=[{"item": x, "via": "obf"} for x in items],
                        warnings=warns,
                    )
                merged = _merge_lookup_with_printed(
                    items,
                    identity,
                    layer="obf",
                    source="open_beauty_facts",
                    calls=calls,
                )
                merged.warnings = warns
                return merged

    # 3) web_search slot
    if time.monotonic() < deadline and web_lookup_budget.web_lookup_enabled():
        if web_lookup_budget.try_consume(user_id):
            t0 = time.perf_counter()
            web = lookup_via_web_search(
                identity.product_name, identity.brand_name
            )
            calls.append(
                {
                    "provider": "gemini",
                    "purpose": "web_search",
                    "model": "gemini-3.1-flash-lite",
                    "tokens_in": 0,
                    "tokens_out": 0,
                    "latency_ms": int((time.perf_counter() - t0) * 1000),
                }
            )
            if web and web.ingredients_text:
                items = normalize_inci_items(web.ingredients_text)
                grounded = getattr(web, "grounded_text", None) or None
                ok, _reason = validate_ingredient_list(
                    items,
                    source="web_search",
                    identity=None,
                    grounded_text=grounded,
                )
                if ok:
                    warns = _warn_for(
                        items,
                        source="web_search",
                        identity=identity,
                        grounded_text=grounded,
                    )
                    # Never write web results to catalog (Decision 2).
                    if len(items) >= MIN_INGREDIENTS_FOR_VERDICT:
                        return ResolutionResult(
                            ingredients_text=", ".join(items),
                            ingredient_basis="full",
                            layer="web_existing",
                            source="web_search",
                            calls=calls,
                            traces=[
                                {"item": x, "via": "web_search"} for x in items
                            ],
                            warnings=warns,
                        )
                    merged = _merge_lookup_with_printed(
                        items,
                        identity,
                        layer="web_existing",
                        source="web_search",
                        calls=calls,
                    )
                    merged.warnings = warns
                    return merged

    # 4) photo list
    if identity.is_back_label_with_ingredients or (
        identity.extracted_inci_text or ""
    ).strip():
        items = normalize_inci_items(identity.extracted_inci_text)
        ok, _reason = validate_ingredient_list(
            items, source="photo_list", identity=identity
        )
        if ok:
            cat_id = store_pack_validated(session, identity, items)
            return ResolutionResult(
                ingredients_text=", ".join(items),
                ingredient_basis="full",
                layer="photo_list",
                source="label",
                catalog_id=cat_id,
                calls=calls,
                traces=[{"item": x, "via": "photo_list"} for x in items],
            )

    # 5) printed info (partial — never catalog)
    printed = _printed_info(identity)
    if printed:
        printed.calls = calls
        return printed

    # 6) FIX-3 estimate rung (last resort; never catalog; kill switch ON by default)
    if estimate_enabled() and time.monotonic() < deadline:
        t0 = time.perf_counter()
        claim_texts = [
            (c.text or "").strip()
            for c in (identity.claims or [])
            if (getattr(c, "text", None) or "").strip()
        ]
        est = lookup_via_estimate(
            identity.product_name,
            identity.brand_name,
            variant=identity.variant or "",
            category=identity.product_category or "",
            claims=claim_texts,
        )
        calls.append(
            {
                "provider": "gemini",
                "purpose": "estimate",
                "model": "gemini-3.1-flash-lite",
                "tokens_in": 0,
                "tokens_out": 0,
                "latency_ms": int((time.perf_counter() - t0) * 1000),
            }
        )
        conf = (getattr(est, "estimate_confidence", None) or "low").lower() if est else "low"
        if est and conf == "high" and (est.ingredients_text or "").strip():
            items = normalize_inci_items(est.ingredients_text)
            ok, _ = validate_ingredient_list(items, source="obf", identity=None)
            if ok and items:
                return ResolutionResult(
                    ingredients_text=", ".join(items),
                    ingredient_basis="estimated",
                    layer="estimate",
                    source="estimate",
                    calls=calls,
                    traces=[{"item": x, "via": "estimate"} for x in items],
                    estimate_confidence="high",
                )
        # medium/low (or empty high): pack claims + product-type path — never
        # use the guessed list. Re-run printed_info; if still empty, return
        # estimated_low with empty list so main can still build a report.
        printed2 = _printed_info(identity)
        if printed2 and printed2.ingredients_text:
            printed2.calls = calls
            printed2.ingredient_basis = "estimated_low"
            printed2.layer = "estimate"
            printed2.source = "estimate_low"
            printed2.estimate_confidence = conf if est else "low"
            return printed2
        return ResolutionResult(
            ingredients_text="",
            ingredient_basis="estimated_low",
            layer="estimate",
            source="estimate_low",
            calls=calls,
            estimate_confidence=conf if est else "low",
        )

    # 7) none — only when estimate disabled / out of budget
    return ResolutionResult(
        ingredients_text="",
        ingredient_basis="none",
        layer="none",
        source="none",
        calls=calls,
    )
