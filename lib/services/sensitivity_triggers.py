"""PROMPT 55A — deterministic personal sensitivity trigger matching.

TODO(expert-review): mapping to be reviewed by a dermatologist.
This module produces no health claims — only "contains X" style matches
against declared INCI tokens the user chose as personal triggers.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable

# --- fragrance ----------------------------------------------------------------
# Benzyl alcohol is intentionally excluded: it is a very common preservative /
# solvent and is not a reliable "fragrance" signal on its own.
_FRAGRANCE_NAMES: tuple[str, ...] = (
    "parfum",
    "fragrance",
    "aroma",
    "linalool",
    "limonene",
    "citronellol",
    "geraniol",
    "eugenol",
    "isoeugenol",
    "coumarin",
    "citral",
    "farnesol",
    "benzyl salicylate",
    "benzyl benzoate",
    "cinnamal",
    "cinnamyl alcohol",
    "hexyl cinnamal",
    "amyl cinnamal",
    "hydroxycitronellal",
    "alpha-isomethyl ionone",
    "butylphenyl methylpropional",
)

# --- vitamin C ----------------------------------------------------------------
_VITAMIN_C_NAMES: tuple[str, ...] = (
    "ascorbic acid",
    "l-ascorbic acid",
    "ascorbyl glucoside",
    "sodium ascorbyl phosphate",
    "magnesium ascorbyl phosphate",
    "ascorbyl palmitate",
    "tetrahexyldecyl ascorbate",
    "ascorbyl tetraisopalmitate",
    "3-o-ethyl ascorbic acid",
    "ethyl ascorbic acid",
)

# --- retinoids ----------------------------------------------------------------
_RETINOID_NAMES: tuple[str, ...] = (
    "retinol",
    "retinal",
    "retinaldehyde",
    "retinyl palmitate",
    "retinyl acetate",
    "retinyl propionate",
    "retinyl linoleate",
    "hydroxypinacolone retinoate",
    "retinoic acid",
    "tretinoin",
    "adapalene",
    "granactive retinoid",
)

# --- acids (AHA/BHA) — citric acid / lactate-citrate salts are NOT matched ----
_ACID_NAMES: tuple[str, ...] = (
    "glycolic acid",
    "lactic acid",
    "mandelic acid",
    "malic acid",
    "tartaric acid",
    "salicylic acid",
    "betaine salicylate",
)

# --- essential oils -----------------------------------------------------------
# Match INCI entries that contain "oil" AND a botanical genus / known EO name.
_EO_GENUS_NEEDLES: tuple[str, ...] = (
    "lavandula",
    "citrus",
    "mentha",
    "melaleuca",
    "eucalyptus",
    "rosmarinus",
    "cymbopogon",
    "cananga",
    "pelargonium",
    "salvia",
    "thymus",
    "origanum",
    "cinnamomum",
    "syzygium",
    "eugenia",
    "juniperus",
    "pinus",
    "pogostemon",
    "santalum",
    "jasminum",
    "rosa damascena",
    "matricaria",
    "chamaemelum",
    "ocimum",
    "illicium",
    "foeniculum",
    "boswellia",
)

# Carrier / non-EO oils that must never match even if they contain "oil".
_EO_NEGATIVE_NEEDLES: tuple[str, ...] = (
    "simmondsia",
    "jojoba",
    "olea",
    "olive",
    "prunus amygdalus",
    "sweet almond",
    "helianthus",
    "sunflower",
    "argan",
    "cocos",
    "coconut",
    "butyrospermum",
    "shea",
    "vitis vinifera",
    "grapeseed",
    "grape seed",
    "rosa canina",
    "rosehip",
    "rose hip",
    "squalane",
    "mineral oil",
    "paraffinum",
)

TRIGGER_CODE_TO_NAMES: dict[str, tuple[str, ...]] = {
    "fragrance": _FRAGRANCE_NAMES,
    "vitamin_c": _VITAMIN_C_NAMES,
    "retinoids": _RETINOID_NAMES,
    "acids": _ACID_NAMES,
    "essential_oils": (),  # handled specially
}

# All 5 groups — used by the post-AI safety net to drop generic irritant flags
# that belong to a group the user did not select.
ALL_TRIGGER_GROUPS: tuple[str, ...] = tuple(TRIGGER_CODE_TO_NAMES.keys())


def normalize_inci_token(raw: str) -> str:
    """Lowercase, strip punctuation/parentheses noise, collapse whitespace."""
    text = unicodedata.normalize("NFKC", raw or "")
    text = text.casefold()
    # Drop parenthetical asides but keep the inner words as separate tokens later.
    text = text.replace("(", " ").replace(")", " ")
    text = text.replace("/", " ").replace(",", " ").replace(";", " ")
    text = re.sub(r"[^a-z0-9+\-\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def split_ingredients(ingredients_text: str) -> list[str]:
    """Split a raw INCI blob into candidate ingredient phrases."""
    if not ingredients_text:
        return []
    # FIX-3: locant-safe CSV split; bullets/pipes are separators too.
    from lib.services.scan_list_validators import split_inci_list

    normalized = (
        ingredients_text.replace("•", ",").replace("|", ",").replace("\n", ",")
    )
    out: list[str] = []
    for part in split_inci_list(normalized):
        cleaned = part.strip()
        if cleaned:
            out.append(cleaned)
    return out


def _word_boundary_match(haystack: str, needle: str) -> bool:
    """True when needle appears as a whole word/phrase in haystack."""
    if not needle or not haystack:
        return False
    pattern = r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])"
    return re.search(pattern, haystack) is not None


def _match_named_group(
    tokens: list[str],
    names: Iterable[str],
    code: str,
) -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    seen: set[str] = set()
    name_list = tuple(normalize_inci_token(n) for n in names)
    for original in tokens:
        norm = normalize_inci_token(original)
        if not norm:
            continue
        for name in name_list:
            if _word_boundary_match(norm, name):
                key = f"{code}:{name}"
                if key in seen:
                    break
                seen.add(key)
                hits.append({"code": code, "ingredient": original.strip()})
                break
    return hits


def _match_essential_oils(tokens: list[str]) -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    seen: set[str] = set()
    for original in tokens:
        norm = normalize_inci_token(original)
        if not norm:
            continue
        if "oil" not in norm.split() and "oil" not in norm:
            # Require the word "oil" somewhere in the token.
            if not _word_boundary_match(norm, "oil"):
                continue
        if not _word_boundary_match(norm, "oil") and " oil" not in f" {norm}":
            continue
        if any(_word_boundary_match(norm, neg) or neg in norm for neg in _EO_NEGATIVE_NEEDLES):
            # Citrus fruit extract / citric acid are not oils — still skip carriers.
            continue
        # Explicit non-oil citrus forms.
        if "extract" in norm and "oil" not in norm:
            continue
        if _word_boundary_match(norm, "citric acid"):
            continue
        matched_genus = False
        for genus in _EO_GENUS_NEEDLES:
            if genus in norm:
                # Citrus peel/leaf/flower oil yes; bare citrus fruit extract no
                # (already excluded when no oil). Require oil for citrus too.
                if genus == "citrus" and not (
                    "peel" in norm or "leaf" in norm or "flower" in norm or "oil" in norm
                ):
                    continue
                matched_genus = True
                break
        if not matched_genus:
            continue
        key = normalize_inci_token(original)
        if key in seen:
            continue
        seen.add(key)
        hits.append({"code": "essential_oils", "ingredient": original.strip()})
    return hits


def match_triggers(
    ingredients: str,
    triggers: Iterable[str],
) -> list[dict[str, str]]:
    """Return [{code, ingredient}] for selected trigger groups found in INCI text."""
    wanted = [t.strip().lower() for t in (triggers or []) if str(t).strip()]
    if not wanted:
        return []
    tokens = split_ingredients(ingredients)
    # Also allow whole-string matching when the list has no commas.
    if len(tokens) <= 1 and ingredients.strip():
        tokens = [ingredients.strip()]
        # Plus comma-split of the same for "Linalool, Limonene" inside one field.
        tokens = split_ingredients(ingredients) or tokens

    results: list[dict[str, str]] = []
    for code in wanted:
        if code == "essential_oils":
            results.extend(_match_essential_oils(tokens))
            continue
        names = TRIGGER_CODE_TO_NAMES.get(code)
        if not names:
            continue
        results.extend(_match_named_group(tokens, names, code))
    return results


def ingredient_matches_any_trigger_group(ingredient_name: str) -> str | None:
    """If this ingredient belongs to one of the 5 groups, return that code."""
    tokens = [ingredient_name]
    for code, names in TRIGGER_CODE_TO_NAMES.items():
        if code == "essential_oils":
            continue
        if _match_named_group(tokens, names, code):
            return code
    if _match_essential_oils(tokens):
        return "essential_oils"
    # Fragrance allergens may appear without the word Parfum.
    if _match_named_group(tokens, _FRAGRANCE_NAMES, "fragrance"):
        return "fragrance"
    return None


def filter_flags_outside_triggers(
    flags: list[dict],
    *,
    mode: str,
    triggers: Iterable[str],
) -> list[dict]:
    """Drop AI-listed harmful items that belong to an unselected trigger group.

    Items matching no group stay. Used for mode none/specific safety net.
    """
    if mode == "all":
        return list(flags or [])
    allowed = {t.strip().lower() for t in (triggers or []) if str(t).strip()}
    kept: list[dict] = []
    for flag in flags or []:
        name = str(flag.get("name") or flag.get("id") or "").strip()
        group = ingredient_matches_any_trigger_group(name) if name else None
        if group is None:
            kept.append(flag)
            continue
        if mode == "specific" and group in allowed:
            kept.append(flag)
            continue
        # mode none, or specific but group not selected → drop.
    return kept


# PROMPT 55B — plain names of the 5 groups (AR, EN) for personal_note copy.
TRIGGER_PLAIN_NAMES: dict[str, tuple[str, str]] = {
    "fragrance": ("العطور", "fragrance"),
    "vitamin_c": ("فيتامين C", "vitamin C"),
    "retinoids": ("الريتينول", "retinol"),
    "acids": ("أحماض التقشير", "exfoliating acids"),
    "essential_oils": ("الزيوت العطرية", "essential oils"),
}


def trigger_plain_name(code: str, *, arabic: bool) -> str:
    """Plain, non-clinical name of a trigger group ('' for unknown codes)."""
    pair = TRIGGER_PLAIN_NAMES.get((code or "").strip().lower())
    if not pair:
        return ""
    return pair[0] if arabic else pair[1]


def _trigger_reason(code: str, *, arabic: bool) -> str:
    if arabic:
        return {
            "fragrance": "إنتي حددتي إن العطور بتضايق بشرتكِ",
            "vitamin_c": "إنتي حددتي إن فيتامين C بيضايق بشرتكِ",
            "retinoids": "إنتي حددتي إن الريتينول بيضايق بشرتكِ",
            "acids": "إنتي حددتي إن أحماض التقشير بتضايق بشرتكِ",
            "essential_oils": "إنتي حددتي إن الزيوت العطرية بتضايق بشرتكِ",
        }.get(code, "إنتي حددتي إنه بيضايق بشرتكِ")
    return {
        "fragrance": "you told us fragrance bothers your skin",
        "vitamin_c": "you told us vitamin C bothers your skin",
        "retinoids": "you told us retinol bothers your skin",
        "acids": "you told us exfoliating acids bother your skin",
        "essential_oils": "you told us essential oils bother your skin",
    }.get(code, "you told us this bothers your skin")


def apply_sensitivity_postprocess(
    analysis: dict,
    ingredients_text: str,
    *,
    mode: str,
    triggers: Iterable[str] | None = None,
    language: str = "en",
) -> dict:
    """Adjust harmful list / score for sensitivity mode; add personal_trigger_matches.

    TODO(expert-review): approved hard-concern list — until then, non-group AI
    flags (e.g. mercury) are kept in every mode as-is.
    """
    out = dict(analysis or {})
    mode_n = (mode or "none").strip().lower()
    trigger_list = [t.strip().lower() for t in (triggers or []) if str(t).strip()]
    arabic = (language or "en").lower().startswith("ar")
    raw_flags = list(out.get("harmful_ingredients") or [])

    if mode_n == "all":
        out["harmful_ingredients"] = raw_flags
        out["personal_trigger_matches"] = []
        return out

    filtered = filter_flags_outside_triggers(
        raw_flags, mode=mode_n, triggers=trigger_list
    )
    matches: list[dict[str, str]] = []
    if mode_n == "specific" and trigger_list:
        matches = match_triggers(ingredients_text, trigger_list)
        existing = {
            str(f.get("name") or "").casefold() for f in filtered if isinstance(f, dict)
        }
        for hit in matches:
            name = hit["ingredient"]
            if name.casefold() in existing:
                continue
            filtered.append(
                {
                    "name": name,
                    "reason": _trigger_reason(hit["code"], arabic=arabic),
                }
            )
            existing.add(name.casefold())

    out["harmful_ingredients"] = filtered
    out["personal_trigger_matches"] = matches

    if not filtered:
        # Dropped sensitizer-only flags must not keep a red/low score.
        score = int(out.get("safety_score") or 0)
        out["safety_score"] = max(score, 7)
        out["skin_type_compatibility"] = True
    elif mode_n == "specific" and matches:
        out["safety_score"] = min(int(out.get("safety_score") or 10), 6)
        out["skin_type_compatibility"] = False

    return out
