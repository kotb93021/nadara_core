"""Rule-based skincare ingredient usage guidance (VIP feature).

Framed as when/how to use actives together — not alarming "conflict" alerts.
Every rule carries reviewed_by_expert=False until a pharmacist/dermatologist
signs off. I am not a clinician.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

Guidance = Literal["separate_am_pm", "alternate_nights", "avoid_same_session"]
Severity = Literal["medium", "info"]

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


FAMILIES: tuple[IngredientFamily, ...] = (
    IngredientFamily(
        key="retinoids",
        label_ar="الريتينول/الريتينويدات",
        label_en="Retinol / Retinoids",
        # Single family covering retinol, tretinoin, adapalene, etc. —
        # guidance stays generic (no product-specific claims).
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
        aliases=(
            "glycolic acid",
            "lactic acid",
            "mandelic acid",
            "tartaric acid",
            "malic acid",
            "citric acid",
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
                f"{a} و{b} ممكن يتستخدموا في نفس الروتين، بس الأحسن في أوقات "
                f"مختلفة: {am_item} الصبح و{pm_item} بالليل."
            )
        if guidance == "alternate_nights":
            return (
                f"{a} و{b} قويين على البشرة لو اتحطوا مع بعض. "
                f"جرّبي ليلة {a} وليلة {b}، وراقبي بشرتك."
            )
        # avoid_same_session
        return (
            f"{a} و{b} الاتنين مقشّرات. الأحسن ما يتحطوش في نفس الجلسة، "
            f"خليهم في أيام مختلفة."
        )
    # English fallback (UI is primarily AR).
    if guidance == "separate_am_pm":
        return (
            f"{a} and {b} can share a routine, but better at different times: "
            f"{am_item} in the morning and {pm_item} at night."
        )
    if guidance == "alternate_nights":
        return (
            f"{a} and {b} are strong together. Try {a} one night and {b} "
            f"the next, and watch your skin."
        )
    return (
        f"{a} and {b} are both exfoliants. Better not in the same session — "
        f"use them on different days."
    )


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
        routine_slots: optional map of product name → "am"|"pm"|"day_N".
            When both products of a pair are already separated by slot,
            the warning is omitted. Current app routines store free-text
            morning/night steps without per-product slots — callers typically
            leave this None (see B4 report).
        """
        arabic = (language or "ar").lower().startswith("ar")
        prepared: list[tuple[str, set[str]]] = []
        for index, product in enumerate(products):
            name = str(product.get("name") or "").strip() or f"Product {index + 1}"
            families = detect_families(str(product.get("ingredients_text") or ""))
            prepared.append((name, families))

        conflicts: list[dict[str, Any]] = []
        seen: set[tuple[Any, ...]] = set()

        for name, families in prepared:
            for rule in CONFLICT_RULES:
                if rule.family_a in families and rule.family_b in families:
                    dedupe = ("self", name, rule.family_a, rule.family_b)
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
                    if routine_slots and _already_separated(
                        name_a, name_b, routine_slots
                    ):
                        continue
                    dedupe = (
                        "pair",
                        _pair_key(name_a, name_b),
                        _pair_key(rule.family_a, rule.family_b),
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
                        )
                    )

        severity_rank = {"medium": 0, "info": 1}
        conflicts.sort(
            key=lambda c: severity_rank.get(c.get("severity", "medium"), 9)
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
    ) -> dict[str, Any]:
        family_a_label = _family_label(rule.family_a, "ar" if arabic else "en")
        family_b_label = _family_label(rule.family_b, "ar" if arabic else "en")

        # Resolve which product name is AM vs PM when guidance needs it.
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
        reason = message  # keep reason aligned with guidance text for UI

        return {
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
            "reason": reason,
            "message": message,
            "footer": footer,
            "same_product": same_product,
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
    # am vs pm, or different day keys
    return True


conflict_checker_service = ConflictCheckerService()
