"""PROMPT 55B — the short personal note shown on a scan report.

The deterministic templates below are the always-valid path. A model-written
candidate (if one is ever supplied) is used only when it passes
``validate_personal_note``; otherwise the template is used.

Standing rules enforced here:
* never «آمن» / "safe" and never a profession claim;
* never a skin-type label — a mismatch reads "isn't a match for your skin";
* sensitivity mode (0.5): ``none`` never mentions sensitivity or triggers,
  ``specific`` may name only her own trigger groups (plain names),
  ``all`` may mention gentle care only;
* "passed" comes from the single pass rule ``scan_is_concerning``.
"""

from __future__ import annotations

import hashlib
import re
from types import SimpleNamespace
from typing import Any, Iterable

from lib.services.chat_templates import normalize_ar_for_match
from lib.services.owned_products_eligibility import (
    scan_has_no_verdict,
    scan_is_concerning,
)
from lib.services.sensitivity_triggers import (
    TRIGGER_PLAIN_NAMES,
    match_triggers,
    trigger_plain_name,
)
from lib.services.skin_type_labels import (
    contains_skin_type_label,
    neutralize_skin_type_labels,
)

PERSONAL_NOTE_MAX_LEN = 280
_MAX_INGREDIENT_CHARS = 60
_VARIANT_COUNT = 3

# --- exact fallback templates (AR = Egyptian dialect) --------------------------
# Variant 0 of each bank is the original 55B wording (empty product_id → 0).
_PASSED_AR_VARIANTS = (
    (
        "بشرتك ليها طبيعتها الخاصة، فبنقيس كل منتج عليكي إنتي مش على حد تاني. "
        "المنتج ده عدّى الفحص حسب اللي حددتيه. "
        "جرّبيه على جزء صغير الأول وراقبي بشرتك كام يوم."
    ),
    (
        "كل بشرة ليها طبيعتها، فبنشوف المنتج عليكي إنتي. "
        "عدّى الفحص حسب اللي حددتيه. "
        "جرّبيه على حتة صغيرة الأول وراقبي ردّة فعل بشرتك."
    ),
    (
        "بنقيس كل منتج على اللي إنتي حددتيه، مش على حد تاني. "
        "المنتج ده عدّى الفحص. "
        "جرّبيه بلطف الأول وراقبي بشرتك كام يوم."
    ),
)
_PASSED_EN_VARIANTS = (
    (
        "Your skin is one of a kind, so we check every product against you, not "
        "anyone else. This one passed the check based on what you told us. "
        "Try it on a small area first and watch how your skin feels for a few days."
    ),
    (
        "Every skin is different, so we check this one against what you told us. "
        "It passed the check. "
        "Patch-test a small area first and watch how your skin feels."
    ),
    (
        "We measure every product against your choices, not anyone else's. "
        "This one passed the check. "
        "Try a little first and watch your skin for a few days."
    ),
)
_PASSED_AR = _PASSED_AR_VARIANTS[0]
_PASSED_EN = _PASSED_EN_VARIANTS[0]

_PASSED_ALL_AR_VARIANTS = (
    (
        "اتفحص بعناية زيادة عشان البشرة اللي بتتهيج بسهولة. "
        "المنتج ده عدّى الفحص. "
        "جرّبيه على حتة صغيرة الأول وراقبي بشرتك كام يوم."
    ),
    (
        "راجعناه بحرص زيادة للبشرة اللي بتتهيج بسهولة. "
        "عدّى الفحص. "
        "جرّبيه بلطف الأول وراقبي ردّة فعل بشرتك."
    ),
    (
        "اتفحص بعناية زيادة للبشرة اللي بتتهيج بسهولة. "
        "المنتج ده عدّى الفحص حسب فحصنا. "
        "جرّبيه على جزء صغير الأول."
    ),
)
_PASSED_ALL_EN_VARIANTS = (
    (
        "Checked with extra care for easily irritated skin. "
        "This one passed the check. "
        "Try it on a small area first and watch how your skin feels for a few days."
    ),
    (
        "We reviewed this with extra care for easily irritated skin. "
        "It passed the check. "
        "Patch-test a small area first and watch how your skin feels."
    ),
    (
        "Checked with extra care for skin that gets irritated easily. "
        "This one passed the check based on our review. "
        "Try a little first and watch your skin for a few days."
    ),
)

# specific-mode green: ``{groups}`` = plain names of her unmatched trigger groups.
_PASSED_SPECIFIC_AR_VARIANTS = (
    (
        "مفيش فيه {groups} اللي حددتيها. "
        "المنتج ده عدّى الفحص حسب اللي حددتيه. "
        "جرّبيه على حتة صغيرة الأول وراقبي بشرتك."
    ),
    (
        "ما فيهوش {groups} اللي إنتي حددتيها. "
        "عدّى الفحص. "
        "جرّبيه بلطف الأول وراقبي ردّة فعل بشرتك."
    ),
    (
        "خالي من {groups} اللي قلتيلنا عليها. "
        "المنتج ده عدّى الفحص. "
        "جرّبيه على جزء صغير الأول كام يوم."
    ),
)
_PASSED_SPECIFIC_EN_VARIANTS = (
    (
        "It has none of the {groups} you told us about. "
        "This one passed the check based on what you told us. "
        "Try it on a small area first and watch your skin."
    ),
    (
        "None of the {groups} you flagged are in this one. "
        "It passed the check. "
        "Patch-test a small area first and watch how your skin feels."
    ),
    (
        "No {groups} from what you told us. "
        "This one passed the check. "
        "Try a little first and watch your skin for a few days."
    ),
)

_TRIGGER_AR_VARIANTS = (
    (
        "بشرتك ليها طبيعتها الخاصة، وإنتي قلتي لنا إن {ingredient} بيضايقها. "
        "المنتج ده فيه {ingredient}، فمش متوافق مع بشرتك. "
        "دوّري على بديل من غيره."
    ),
    (
        "إنتي قلتيلنا إن {ingredient} بيضايق بشرتك. "
        "المنتج ده فيه {ingredient}، فمش هيناسبك. "
        "دوّري على بديل من غيره."
    ),
    (
        "حسب اللي حددتيه، {ingredient} مش مناسب لبشرتك. "
        "المنتج ده فيه {ingredient}. "
        "جرّبي تدوري على بديل من غيره."
    ),
)
_TRIGGER_EN_VARIANTS = (
    (
        "Your skin is one of a kind, and you told us {ingredient} bothers it. "
        "This product contains {ingredient}, so it isn't a match for your skin. "
        "Look for an alternative without it."
    ),
    (
        "You told us {ingredient} bothers your skin. "
        "This product contains {ingredient}, so it won't be a good match. "
        "Look for an alternative without it."
    ),
    (
        "Based on what you shared, {ingredient} isn't a match for your skin. "
        "This product contains {ingredient}. "
        "Try finding one without it."
    ),
)
_TRIGGER_AR = _TRIGGER_AR_VARIANTS[0]
_TRIGGER_EN = _TRIGGER_EN_VARIANTS[0]

# Named-flag OTHER — hard-concern sample identity is Mercury (not Alcohol Denat).
_OTHER_AR_VARIANTS = (
    (
        "بشرتك ليها طبيعتها الخاصة، ومش كل منتج بيناسبها. "
        "المنتج ده فيه {ingredient}، فمش متوافق مع بشرتك حسب فحصنا. "
        "دوّري على بديل بتركيبة أبسط."
    ),
    (
        "مش كل تركيبة بتناسب بشرتك. "
        "المنتج ده فيه {ingredient}، فمش متوافق حسب فحصنا. "
        "دوّري على بديل أبسط."
    ),
    (
        "حسب فحصنا، المنتج ده فيه {ingredient} ومش متوافق مع بشرتك. "
        "دوّري على بديل بتركيبة أبسط."
    ),
)
_OTHER_EN_VARIANTS = (
    (
        "Your skin is one of a kind and not every product suits it. "
        "This one contains {ingredient}, so it isn't a match for your skin based "
        "on our check. Look for an alternative with a simpler formula."
    ),
    (
        "Not every formula suits your skin. "
        "This one contains {ingredient}, so it isn't a match based on our check. "
        "Look for a simpler alternative."
    ),
    (
        "Based on our check, this contains {ingredient} and isn't a match for "
        "your skin. Look for an alternative with a simpler formula."
    ),
)
_OTHER_AR = _OTHER_AR_VARIANTS[0]
_OTHER_EN = _OTHER_EN_VARIANTS[0]

_OTHER_NO_INGREDIENT_AR_VARIANTS = (
    (
        "بشرتك ليها طبيعتها الخاصة، ومش كل منتج بيناسبها. "
        "المنتج ده مش متوافق مع بشرتك حسب فحصنا. "
        "دوّري على بديل بتركيبة أبسط."
    ),
    (
        "مش كل منتج بيناسب بشرتك. "
        "ده مش متوافق حسب فحصنا. "
        "دوّري على بديل أبسط."
    ),
    (
        "حسب فحصنا المنتج ده مش متوافق مع بشرتك. "
        "دوّري على بديل بتركيبة أبسط."
    ),
)
_OTHER_NO_INGREDIENT_EN_VARIANTS = (
    (
        "Your skin is one of a kind and not every product suits it. "
        "This one isn't a match for your skin based on our check. "
        "Look for an alternative with a simpler formula."
    ),
    (
        "Not every product suits your skin. "
        "This one isn't a match based on our check. "
        "Look for a simpler alternative."
    ),
    (
        "Based on our check, this isn't a match for your skin. "
        "Look for an alternative with a simpler formula."
    ),
)
_OTHER_NO_INGREDIENT_AR = _OTHER_NO_INGREDIENT_AR_VARIANTS[0]
_OTHER_NO_INGREDIENT_EN = _OTHER_NO_INGREDIENT_EN_VARIANTS[0]

# --- banned wording ---------------------------------------------------------------
_EN_SAFE = re.compile(r"\b(?:un)?safe(?:ly|ty|st|r)?\b", re.IGNORECASE)
# Checked on the Arabic-normalized text (ة→ه, أ→ا) so آمن / آمنة / امن all hit.
_AR_SAFE = re.compile(r"(?<![\u0600-\u06FF])(?:ال)?(?:امن|امنه|امنين|امنات)(?![\u0600-\u06FF])")
# Detector regexes (not user copy): profession words + profession-style claims.
_EN_PROFESSION = re.compile(
    r"\b(?:pharmac\w*|dermatolog\w*|doctor\w*|physician\w*|nurse\w*|expert\w*|"
    r"clinician\w*|clinical\w*|medical\w*|diagnos\w*|prescrib\w*)\b",
    re.IGNORECASE,
)
_AR_PROFESSION = re.compile(
    r"(?:صيدل|طبيب|دكتور|اخصائي|أخصائي|استشاري|اكلينيك|إكلينيك)\S*"
)

# --- mode rules ----------------------------------------------------------------------
_SENSITIVITY_WORDS = re.compile(r"\bsensitiv\w*|\btrigger\w*|حساس\S*", re.IGNORECASE)
_BOTHER_WORDS = re.compile(
    r"\bbother\w*|بيضايق\S*|بتضايق\S*|يضايق\S*|تضايق\S*|بيزعج\S*",
    re.IGNORECASE,
)

_AR_WORD = r"(?<![\u0600-\u06FF])"
_AR_END = r"(?![\u0600-\u06FF])"
# Plain-name needles per trigger group (EN + AR) used to enforce "only her groups".
_GROUP_NEEDLES: dict[str, re.Pattern[str]] = {
    "fragrance": re.compile(
        rf"\b(?:fragrance|parfum|perfume)\b|{_AR_WORD}(?:ال)?عطور?{_AR_END}",
        re.IGNORECASE,
    ),
    "vitamin_c": re.compile(
        r"\bvitamin\s*c\b|فيتامين\s*(?:c|C|سي)", re.IGNORECASE
    ),
    "retinoids": re.compile(
        r"\bretin\w*|ريتينول|ريتينويد", re.IGNORECASE
    ),
    "acids": re.compile(
        r"\bexfoliating\s+acids?\b|\b(?:aha|bha)s?\b|أحماض|احماض",
        re.IGNORECASE,
    ),
    "essential_oils": re.compile(
        r"\bessential\s+oils?\b|(?:ال)?زيوت\s+(?:ال)?عطرية", re.IGNORECASE
    ),
}


def _is_arabic(lang: str | None) -> bool:
    return (lang or "en").strip().lower().startswith("ar")


def _norm_mode(mode: str | None) -> str:
    m = (mode or "none").strip().lower()
    return m if m in {"none", "all", "specific"} else "none"


def _norm_triggers(triggers: Iterable[str] | None) -> list[str]:
    return [str(t).strip().lower() for t in (triggers or []) if str(t).strip()]


def has_banned_wording(text: str) -> bool:
    """True for «آمن»/"safe" wording or any profession claim."""
    if not text:
        return False
    if _EN_SAFE.search(text) or _EN_PROFESSION.search(text):
        return True
    if _AR_PROFESSION.search(text):
        return True
    if _AR_SAFE.search(normalize_ar_for_match(text)):
        return True
    return False


def validate_personal_note(
    text: str,
    *,
    lang: str = "en",
    mode: str = "none",
    triggers: Iterable[str] | None = None,
) -> bool:
    """True when ``text`` may be shown as a personal note."""
    _ = lang  # rules are bilingual; kept for call-site clarity / future use
    note = (text or "").strip()
    if not note or len(note) > PERSONAL_NOTE_MAX_LEN:
        return False
    if has_banned_wording(note):
        return False
    if contains_skin_type_label(note):
        return False
    mode_n = _norm_mode(mode)
    if mode_n == "none":
        if _SENSITIVITY_WORDS.search(note) or _BOTHER_WORDS.search(note):
            return False
    elif mode_n == "all":
        # Gentle care may be mentioned; "you told us X bothers it" may not.
        if _BOTHER_WORDS.search(note):
            return False
    else:  # specific
        if re.search(r"\bsensitiv\w*|حساس\S*", note, re.IGNORECASE):
            return False
        mine = set(_norm_triggers(triggers))
        for code, pattern in _GROUP_NEEDLES.items():
            if code in mine:
                continue
            if pattern.search(note):
                return False
    return True


def _clean_ingredient(raw: str | None) -> str:
    text = re.sub(r"[\r\n{}]+", " ", str(raw or "")).strip()
    text = re.sub(r"\s+", " ", text)
    if len(text) > _MAX_INGREDIENT_CHARS:
        text = text[:_MAX_INGREDIENT_CHARS].rstrip(" ,;")
    return text


def _variant_index(product_id: str) -> int:
    """Stable 0..2 slot from product id; empty id always picks variant 0."""
    raw = (product_id or "").strip()
    if not raw:
        return 0
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % _VARIANT_COUNT


def _join_plain_groups(codes: Iterable[str], *, arabic: bool) -> str:
    names = [
        trigger_plain_name(c, arabic=arabic)
        for c in codes
        if trigger_plain_name(c, arabic=arabic)
    ]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if arabic:
        return " و".join(names)
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + f", and {names[-1]}"


def _pick(variants: tuple[str, ...], product_id: str) -> str:
    return variants[_variant_index(product_id)]


def fallback_personal_note(
    *,
    lang: str = "en",
    passed: bool,
    ingredient: str = "",
    personal_trigger: bool = False,
    product_id: str = "",
    mode: str = "none",
    triggers: Iterable[str] | None = None,
    unmatched_trigger_codes: Iterable[str] | None = None,
) -> str:
    """Deterministic note — always valid for every mode it can be produced in."""
    arabic = _is_arabic(lang)
    mode_n = _norm_mode(mode)
    if passed:
        if mode_n == "all":
            return _pick(
                _PASSED_ALL_AR_VARIANTS if arabic else _PASSED_ALL_EN_VARIANTS,
                product_id,
            )
        if mode_n == "specific":
            codes = list(unmatched_trigger_codes or _norm_triggers(triggers))
            groups = _join_plain_groups(codes, arabic=arabic)
            if groups:
                template = _pick(
                    _PASSED_SPECIFIC_AR_VARIANTS
                    if arabic
                    else _PASSED_SPECIFIC_EN_VARIANTS,
                    product_id,
                )
                return template.format(groups=groups)
        return _pick(
            _PASSED_AR_VARIANTS if arabic else _PASSED_EN_VARIANTS,
            product_id,
        )
    name = _clean_ingredient(ingredient)
    if not name:
        return _pick(
            _OTHER_NO_INGREDIENT_AR_VARIANTS
            if arabic
            else _OTHER_NO_INGREDIENT_EN_VARIANTS,
            product_id,
        )
    if personal_trigger:
        template = _pick(
            _TRIGGER_AR_VARIANTS if arabic else _TRIGGER_EN_VARIANTS,
            product_id,
        )
    else:
        template = _pick(
            _OTHER_AR_VARIANTS if arabic else _OTHER_EN_VARIANTS,
            product_id,
        )
    return template.format(ingredient=name)


def _flag_name(flag: Any) -> str:
    if isinstance(flag, dict):
        return str(flag.get("name") or flag.get("id") or flag.get("ingredient") or "")
    if isinstance(flag, str):
        return flag
    return str(getattr(flag, "name", "") or "")


def _passes_check(
    *,
    safety_score: int,
    skin_ok: bool,
    harmful: list[Any],
    matches: list[Any],
) -> bool:
    """Single pass rule (``scan_is_concerning``) + her personal trigger hits."""
    probe = SimpleNamespace(
        safety_score=int(safety_score or 0),
        skin_type_compatibility=bool(skin_ok),
        harmful_ingredients=list(harmful or []),
    )
    return (not scan_is_concerning(probe)) and not matches


def build_personal_note(
    *,
    lang: str = "en",
    mode: str = "none",
    triggers: Iterable[str] | None = None,
    safety_score: int,
    skin_ok: bool,
    harmful: Iterable[Any] | None = None,
    personal_trigger_matches: Iterable[Any] | None = None,
    candidate: str | None = None,
    product_id: str = "",
) -> str:
    """Candidate if it validates, otherwise the deterministic fallback."""
    mode_n = _norm_mode(mode)
    trigger_list = _norm_triggers(triggers)
    harmful_list = list(harmful or [])
    matches = [
        m
        for m in (personal_trigger_matches or [])
        if isinstance(m, dict) and str(m.get("ingredient") or "").strip()
    ]
    if mode_n != "specific":
        matches = []
    passed = _passes_check(
        safety_score=safety_score,
        skin_ok=skin_ok,
        harmful=harmful_list,
        matches=matches,
    )
    if candidate and validate_personal_note(
        candidate, lang=lang, mode=mode_n, triggers=trigger_list
    ):
        return candidate.strip()

    if passed:
        # Only name groups the deterministic matcher found no hit for.
        unmatched = list(trigger_list) if mode_n == "specific" else []
        return fallback_personal_note(
            lang=lang,
            passed=True,
            product_id=product_id,
            mode=mode_n,
            triggers=trigger_list,
            unmatched_trigger_codes=unmatched,
        )
    if matches:
        return fallback_personal_note(
            lang=lang,
            passed=False,
            ingredient=str(matches[0].get("ingredient") or ""),
            personal_trigger=True,
            product_id=product_id,
            mode=mode_n,
            triggers=trigger_list,
        )
    ingredient = next((n for n in (_flag_name(f) for f in harmful_list) if n.strip()), "")
    return fallback_personal_note(
        lang=lang,
        passed=False,
        ingredient=ingredient,
        personal_trigger=False,
        product_id=product_id,
        mode=mode_n,
        triggers=trigger_list,
    )


def attach_personal_note(
    analysis: dict[str, Any],
    *,
    lang: str,
    mode: str,
    triggers: Iterable[str] | None,
) -> dict[str, Any]:
    """Return ``analysis`` + ``personal_note`` (validated, neutralized)."""
    out = dict(analysis or {})
    product_id = str(
        out.get("product_id")
        or out.get("product_name")
        or out.get("display_name")
        or ""
    )
    note = build_personal_note(
        lang=lang,
        mode=mode,
        triggers=triggers,
        safety_score=int(out.get("safety_score") or 0),
        skin_ok=bool(out.get("skin_type_compatibility")),
        harmful=out.get("harmful_ingredients") or [],
        personal_trigger_matches=out.get("personal_trigger_matches") or [],
        candidate=str(out.get("personal_note") or "") or None,
        product_id=product_id,
    )
    out["personal_note"] = neutralize_skin_type_labels(note, lang)
    return out


def personal_note_for_scan(
    scan: Any,
    *,
    lang: str,
    mode: str = "none",
    triggers: Iterable[str] | None = None,
    personal_trigger_matches: Iterable[Any] | None = None,
) -> str:
    """Note computed from stored scan facts (history / cache) — no DB column.

    No-verdict scans (identity-only, partial, unverified) get an empty note.
    """
    if scan is None or scan_has_no_verdict(scan):
        return ""
    mode_n = _norm_mode(mode)
    trigger_list = _norm_triggers(triggers)
    matches = list(personal_trigger_matches) if personal_trigger_matches is not None else None
    if matches is None:
        matches = (
            match_triggers(getattr(scan, "ingredients_text", "") or "", trigger_list)
            if mode_n == "specific" and trigger_list
            else []
        )
    product_id = str(
        getattr(scan, "scan_id", None)
        or getattr(scan, "product_id", None)
        or getattr(scan, "product_name", None)
        or ""
    )
    note = build_personal_note(
        lang=lang,
        mode=mode_n,
        triggers=trigger_list,
        safety_score=int(getattr(scan, "safety_score", 0) or 0),
        skin_ok=bool(getattr(scan, "skin_type_compatibility", False)),
        harmful=getattr(scan, "harmful_ingredients", None) or [],
        personal_trigger_matches=matches,
        product_id=product_id,
    )
    return neutralize_skin_type_labels(note, lang)


__all__ = [
    "PERSONAL_NOTE_MAX_LEN",
    "TRIGGER_PLAIN_NAMES",
    "attach_personal_note",
    "build_personal_note",
    "fallback_personal_note",
    "has_banned_wording",
    "personal_note_for_scan",
    "trigger_plain_name",
    "validate_personal_note",
]
