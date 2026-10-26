"""Rule-based skincare ingredient usage tips (tiered VIP / basic).

Framed as when/how to use actives together — not alarming "conflict" alerts.
Every rule carries reviewed_by_expert=False until a pharmacist/dermatologist
signs off. I am not a clinician.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

Guidance = Literal["separate_am_pm", "alternate_nights", "avoid_same_session"]
Severity = Literal["medium", "info"]
SlotLabel = Literal["am", "pm", "both", "unknown"]

FOOTER_AR = "دي نصيحة عامة، ومش بديل لرأي دكتور الجلدية."
FOOTER_EN = "This is general guidance, not a substitute for a dermatologist's advice."


@dataclass(frozen=True)
class IngredientFamily:
    key: str
    label_ar: str
    label_en: str
    aliases: tuple[str, ...]


@dataclass(frozen=True)
class ConflictRule:
    family_a: str
    family_b: str
    severity: Severity
    guidance: Guidance
    am_family: str | None = None
    pm_family: str | None = None
    reviewed_by_expert: bool = False

    @property
    def rule_id(self) -> str:
        return f"{self.family_a}__{self.family_b}"


FAMILIES: tuple[IngredientFamily, ...] = (
    IngredientFamily(
        key="retinoids",
        label_ar="الريتينول/الريتينويدات",
        label_en="Retinol / Retinoids",
        aliases=(
            "retinol",
            "retinal",
            "retinaldehyde",
            "retinoid",
            "retinoids",
            "tretinoin",
            "adapalene",
            "isotretinoin",
            "retinyl palmitate",
            "retinyl acetate",
            "hydroxypinacolone retinoate",
            "granactive retinoid",
            "ريتينول",
            "ريتينويد",
        ),
    ),
    IngredientFamily(
        key="vitamin_c_direct",
        label_ar="فيتامين C (أحماض مباشرة)",
        label_en="Vitamin C (direct acids)",
        aliases=(
            "l-ascorbic acid",
            "ascorbic acid",
            "vitamin c",
            "vit c",
            "vit. c",
            "ethyl ascorbic acid",
            "3-o-ethyl ascorbic acid",
            "فيتامين ج",
            "فيتامين c",
            "حمض الأسكوربيك",
        ),
    ),
    IngredientFamily(
        key="aha",
        label_ar="أحماض AHA",
        label_en="AHA acids",
        # citric acid intentionally omitted (usually a pH adjuster, not an AHA peel).
        aliases=(
            "glycolic acid",
            "lactic acid",
            "mandelic acid",
            "tartaric acid",
            "malic acid",
            "aha",
            "alpha hydroxy",
            "alpha-hydroxy",
            "حمض الجليكوليك",
            "حمض اللاكتيك",
        ),
    ),
    IngredientFamily(
        key="bha",
        label_ar="أحماض BHA",
        label_en="BHA acids",
        aliases=(
            "salicylic acid",
            "bha",
            "beta hydroxy",
            "beta-hydroxy",
            "betaine salicylate",
            "willow bark",
            "حمض الساليسيليك",
        ),
    ),
    IngredientFamily(
        key="benzoyl_peroxide",
        label_ar="بنزويل بيروكسايد",
        label_en="Benzoyl Peroxide",
        aliases=(
            "benzoyl peroxide",
            "benzoylperoxide",
            "bp ",
            "بنزويل بيروكسايد",
        ),
    ),
    IngredientFamily(
        key="niacinamide",
        label_ar="النياسيناميد",
        label_en="Niacinamide",
        aliases=(
            "niacinamide",
            "nicotinamide",
            "vitamin b3",
            "vit b3",
            "نياسيناميد",
            "نيكوتيناميد",
        ),
    ),
    IngredientFamily(
        key="salicylic_acid",
        label_ar="حمض الساليسيليك",
        label_en="Salicylic Acid",
        aliases=(
            "salicylic acid",
            "حمض الساليسيليك",
        ),
    ),
    IngredientFamily(
        key="glycolic_acid",
        label_ar="حمض الجليكوليك",
        label_en="Glycolic Acid",
        aliases=(
            "glycolic acid",
            "حمض الجليكوليك",
        ),
    ),
)


CONFLICT_RULES: tuple[ConflictRule, ...] = (
    ConflictRule(
        family_a="retinoids",
        family_b="vitamin_c_direct",
        severity="medium",
        guidance="separate_am_pm",
        am_family="vitamin_c_direct",
        pm_family="retinoids",
        reviewed_by_expert=False,
    ),
    ConflictRule(
        family_a="retinoids",
        family_b="aha",
        severity="medium",
        guidance="alternate_nights",
        reviewed_by_expert=False,
    ),
    ConflictRule(
        family_a="retinoids",
        family_b="bha",
        severity="medium",
        guidance="alternate_nights",
        reviewed_by_expert=False,
    ),
    ConflictRule(
        family_a="retinoids",
        family_b="benzoyl_peroxide",
        severity="medium",
        guidance="separate_am_pm",
        am_family="benzoyl_peroxide",
        pm_family="retinoids",
        reviewed_by_expert=False,
    ),
    ConflictRule(
        family_a="salicylic_acid",
        family_b="glycolic_acid",
        severity="medium",
        guidance="avoid_same_session",
        reviewed_by_expert=False,
    ),
    # vitamin_c_direct + niacinamide: intentionally removed (no warning).
)


def _normalize_ingredients(text: str) -> str:
    return " ".join((text or "").lower().replace("\n", " ").split())


def detect_families(ingredients_text: str) -> set[str]:
    normalized = _normalize_ingredients(ingredients_text)
    if not normalized:
        return set()
    found: set[str] = set()
    for family in FAMILIES:
        for alias in family.aliases:
            needle = alias.strip().lower()
            if not needle:
                continue
            if needle in normalized:
                found.add(family.key)
                break
    return found


def _family_label(key: str, language: str) -> str:
    arabic = (language or "ar").lower().startswith("ar")
    for family in FAMILIES:
        if family.key == key:
            return family.label_ar if arabic else family.label_en
    return key


def _pair_key(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a <= b else (b, a)


def _slot_for(name: str, routine_slots: dict[str, str] | None) -> SlotLabel:
    if not routine_slots:
        return "unknown"
    raw = (routine_slots.get(name) or "").strip().lower()
    if raw in {"am", "morning"}:
        return "am"
    if raw in {"pm", "evening", "night"}:
        return "pm"
    if raw == "both":
        return "both"
    if raw:
        return "unknown"
    return "unknown"


def _guidance_message(
    *,
    guidance: Guidance,
    product_a: str,
    product_b: str,
    am_item: str,
    pm_item: str,
    arabic: bool,
) -> str:
    a, b = product_a, product_b
    if arabic:
        if guidance == "separate_am_pm":
            return (
                f"نصيحة استخدام: {a} و{b} ممكن يتستخدموا في نفس الروتين، "
                f"والأحسن في أوقات مختلفة — {am_item} الصبح و{pm_item} بالليل."
            )
        if guidance == "alternate_nights":
            return (
                f"نصيحة استخدام: لو {a} و{b} مع بعض كل يوم، البشرة ممكن تتضايق. "
                f"جرّبي ليلة {a} وليلة {b}، وراقبي بشرتك."
            )
        return (
            f"نصيحة استخدام: {a} و{b} الاتنين مقشّرات. الأحسن ما يتحطوش "
            f"في نفس الجلسة — خليهم في أيام مختلفة."
        )
    if guidance == "separate_am_pm":
        return (
            f"Usage tip: {a} and {b} can share a routine, but work better at "
            f"different times — {am_item} in the morning and {pm_item} at night."
        )
    if guidance == "alternate_nights":
        return (
            f"Usage tip: using {a} and {b} together every day may be a lot. "
            f"Try {a} one night and {b} the next, and watch your skin."
        )
    return (
        f"Usage tip: {a} and {b} are both exfoliants. Better not in the same "
        f"session — use them on different days."
    )


def _already_separated_positive(
    *,
    am_item: str,
    pm_item: str,
    arabic: bool,
) -> str:
    if arabic:
        return (
            f"تمام — روتينك بالفعل بيفصل {am_item} الصبح و{pm_item} بالليل. "
            f"دي نصيحة استخدام كويسة."
        )
    return (
        f"Nice — your routine already keeps {am_item} for morning and "
        f"{pm_item} for night. That’s a solid usage tip."
    )


def basic_message_for_pair(
    product_a: str, product_b: str, *, arabic: bool
) -> str:
    if arabic:
        return f"ممكن يحصل تعارض بين {product_a} و{product_b}"
    return f"There may be an interaction between {product_a} and {product_b}"


def to_basic_conflicts(
    full: list[dict[str, Any]],
    *,
    language: str = "ar",
) -> list[dict[str, Any]]:
    """Derive Free/Standard payload from stored/full VIP rows."""
    arabic = (language or "ar").lower().startswith("ar")
    footer = FOOTER_AR if arabic else FOOTER_EN
    out: list[dict[str, Any]] = []
    for item in full:
        if item.get("already_separated"):
            continue
        product_a = str(item.get("product_a") or "")
        product_b = str(item.get("product_b") or product_a)
        rule_id = str(item.get("rule_id") or "")
        if not rule_id:
            fa = str(item.get("family_a_key") or "")
            fb = str(item.get("family_b_key") or "")
            rule_id = f"{fa}__{fb}" if fa and fb else "unknown"
        out.append(
            {
                "rule_id": rule_id,
                "severity": str(item.get("severity") or "medium"),
                "product_a": product_a,
                "product_b": product_b,
                "slot_a": str(item.get("slot_a") or "unknown"),
                "slot_b": str(item.get("slot_b") or "unknown"),
                "basic_message": basic_message_for_pair(
                    product_a, product_b, arabic=arabic
                ),
                "footer": footer,
            }
        )
    return out


class ConflictCheckerService:
    """Detects active pairs that need usage guidance across products."""

    def check_products(
        self,
        products: list[dict[str, Any]],
        *,
        language: str = "ar",
        routine_slots: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        """
        products: [{ "name": str, "ingredients_text": str }]
        routine_slots: optional map of product name → "am"|"pm"|"both".
            For separate_am_pm pairs already on different AM/PM slots, emit a
            positive already_separated tip instead of omitting. Other guidance
            types still skip when separated.
        """
        arabic = (language or "ar").lower().startswith("ar")
        prepared: list[tuple[str, set[str]]] = []
        for index, product in enumerate(products):
            name = str(product.get("name") or "").strip() or f"Product {index + 1}"
            families = detect_families(str(product.get("ingredients_text") or ""))
            prepared.append((name, families))

        conflicts: list[dict[str, Any]] = []
        # Dedupe by (self|pair identity, rule_id) so dual-family membership
        # (e.g. salicylic → bha + salicylic_acid) never doubles a tip.
        seen: set[tuple[Any, ...]] = set()

        for name, families in prepared:
            for rule in CONFLICT_RULES:
                if rule.family_a in families and rule.family_b in families:
                    dedupe = ("self", name, rule.rule_id)
                    if dedupe in seen:
                        continue
                    seen.add(dedupe)
                    conflicts.append(
                        self._conflict_payload(
                            product_a=name,
                            product_b=name,
                            rule=rule,
                            arabic=arabic,
                            same_product=True,
                            family_on_a=rule.family_a,
                            family_on_b=rule.family_b,
                            routine_slots=routine_slots,
                            already_separated=False,
                        )
                    )

        for i in range(len(prepared)):
            name_a, families_a = prepared[i]
            for j in range(i + 1, len(prepared)):
                name_b, families_b = prepared[j]
                for rule in CONFLICT_RULES:
                    a_has_first = (
                        rule.family_a in families_a and rule.family_b in families_b
                    )
                    b_has_first = (
                        rule.family_a in families_b and rule.family_b in families_a
                    )
                    if not (a_has_first or b_has_first):
                        continue

                    separated = bool(
                        routine_slots
                        and _already_separated(name_a, name_b, routine_slots)
                    )
                    if separated and rule.guidance != "separate_am_pm":
                        continue

                    dedupe = (
                        "pair",
                        _pair_key(name_a, name_b),
                        rule.rule_id,
                    )
                    if dedupe in seen:
                        continue
                    seen.add(dedupe)
                    family_on_a = (
                        rule.family_a if a_has_first else rule.family_b
                    )
                    family_on_b = (
                        rule.family_b if a_has_first else rule.family_a
                    )
                    conflicts.append(
                        self._conflict_payload(
                            product_a=name_a,
                            product_b=name_b,
                            rule=rule,
                            arabic=arabic,
                            same_product=False,
                            family_on_a=family_on_a,
                            family_on_b=family_on_b,
                            routine_slots=routine_slots,
                            already_separated=separated
                            and rule.guidance == "separate_am_pm",
                        )
                    )

        severity_rank = {"medium": 0, "info": 1}
        conflicts.sort(
            key=lambda c: (
                0 if c.get("already_separated") else 1,
                severity_rank.get(c.get("severity", "medium"), 9),
            )
        )
        return conflicts

    def _conflict_payload(
        self,
        *,
        product_a: str,
        product_b: str,
        rule: ConflictRule,
        arabic: bool,
        same_product: bool,
        family_on_a: str,
        family_on_b: str,
        routine_slots: dict[str, str] | None,
        already_separated: bool,
    ) -> dict[str, Any]:
        family_a_label = _family_label(rule.family_a, "ar" if arabic else "en")
        family_b_label = _family_label(rule.family_b, "ar" if arabic else "en")

        am_item = product_a
        pm_item = product_b
        if rule.guidance == "separate_am_pm" and rule.am_family and rule.pm_family:
            if family_on_a == rule.am_family:
                am_item, pm_item = product_a, product_b
            elif family_on_b == rule.am_family:
                am_item, pm_item = product_b, product_a
            elif family_on_a == rule.pm_family:
                am_item, pm_item = product_b, product_a
            else:
                am_item, pm_item = product_a, product_b

        display_a = product_a
        display_b = product_a if same_product else product_b
        if already_separated:
            message = _already_separated_positive(
                am_item=am_item if not same_product else _family_label(
                    rule.am_family or rule.family_a, "ar" if arabic else "en"
                ),
                pm_item=pm_item if not same_product else _family_label(
                    rule.pm_family or rule.family_b, "ar" if arabic else "en"
                ),
                arabic=arabic,
            )
        else:
            message = _guidance_message(
                guidance=rule.guidance,
                product_a=display_a,
                product_b=display_b,
                am_item=am_item if not same_product else _family_label(
                    rule.am_family or rule.family_a, "ar" if arabic else "en"
                ),
                pm_item=pm_item if not same_product else _family_label(
                    rule.pm_family or rule.family_b, "ar" if arabic else "en"
                ),
                arabic=arabic,
            )
        footer = FOOTER_AR if arabic else FOOTER_EN

        return {
            "rule_id": rule.rule_id,
            "severity": rule.severity,
            "guidance": rule.guidance,
            "product_a": product_a,
            "product_b": display_b,
            "conflicting_with": display_b if not same_product else product_a,
            "family_a": family_a_label,
            "family_b": family_b_label,
            "family_a_key": rule.family_a,
            "family_b_key": rule.family_b,
            "am_item": am_item,
            "pm_item": pm_item,
            "slot_a": _slot_for(product_a, routine_slots),
            "slot_b": _slot_for(
                product_a if same_product else product_b, routine_slots
            ),
            "reason": message,
            "message": message,
            "footer": footer,
            "same_product": same_product,
            "already_separated": already_separated,
            "reviewed_by_expert": bool(rule.reviewed_by_expert),
        }


def _already_separated(
    name_a: str,
    name_b: str,
    routine_slots: dict[str, str],
) -> bool:
    """True when saved routine already places the pair in different slots."""
    slot_a = (routine_slots.get(name_a) or "").strip().lower()
    slot_b = (routine_slots.get(name_b) or "").strip().lower()
    if not slot_a or not slot_b:
        return False
    if slot_a == slot_b:
        return False
    # Normalize morning/evening aliases
    def norm(s: str) -> str:
        if s in {"am", "morning"}:
            return "am"
        if s in {"pm", "evening", "night"}:
            return "pm"
        return s

    return norm(slot_a) != norm(slot_b)


conflict_checker_service = ConflictCheckerService()
