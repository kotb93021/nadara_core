"""Rule-based skincare ingredient conflict detection (Luxury feature)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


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
    severity: str  # high | medium
    reason_ar: str
    reason_en: str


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
        severity="high",
        reason_ar="الريتينول مع فيتامين C الحمضي قد يزيد تهيج البشرة.",
        reason_en="Retinoids with direct Vitamin C acids may increase irritation.",
    ),
    ConflictRule(
        family_a="retinoids",
        family_b="aha",
        severity="high",
        reason_ar="أحماض AHA مع الريتينول قد تسبب تهيجاً شديداً.",
        reason_en="AHA acids with retinoids can cause strong irritation.",
    ),
    ConflictRule(
        family_a="retinoids",
        family_b="bha",
        severity="high",
        reason_ar="أحماض BHA مع الريتينول قد تضعف حاجز البشرة.",
        reason_en="BHA acids with retinoids may compromise the skin barrier.",
    ),
    ConflictRule(
        family_a="retinoids",
        family_b="benzoyl_peroxide",
        severity="high",
        reason_ar="بنزويل بيروكسايد قد يقلل فعالية الريتينول ويزيد الجفاف.",
        reason_en="Benzoyl peroxide may reduce retinoid efficacy and increase dryness.",
    ),
    ConflictRule(
        family_a="vitamin_c_direct",
        family_b="niacinamide",
        severity="medium",
        reason_ar="فيتامين C مع النياسيناميد بتركيزات عالية قد يسبب احمراراً لدى بعض البشرات.",
        reason_en="Vitamin C with high-concentration niacinamide may cause redness for some skins.",
    ),
    ConflictRule(
        family_a="salicylic_acid",
        family_b="glycolic_acid",
        severity="high",
        reason_ar="الساليسيليك مع الجليكوليك تقشير مزدوج قوي قد يهيج البشرة.",
        reason_en="Salicylic with glycolic is a strong dual exfoliation that may irritate skin.",
    ),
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


class ConflictCheckerService:
    """Detects classic skincare ingredient conflicts across products."""

    def check_products(
        self,
        products: list[dict[str, Any]],
        *,
        language: str = "ar",
    ) -> list[dict[str, Any]]:
        """
        products: [{ "name": str, "ingredients_text": str }]
        Returns list of conflict warning dicts.
        """
        arabic = (language or "ar").lower().startswith("ar")
        prepared: list[tuple[str, set[str]]] = []
        for index, product in enumerate(products):
            name = str(product.get("name") or "").strip() or f"Product {index + 1}"
            families = detect_families(str(product.get("ingredients_text") or ""))
            prepared.append((name, families))

        conflicts: list[dict[str, Any]] = []
        seen: set[tuple[Any, ...]] = set()

        # Same-product conflicts (both actives in one formula).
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
                        )
                    )

        # Cross-product conflicts.
        for i in range(len(prepared)):
            name_a, families_a = prepared[i]
            for j in range(i + 1, len(prepared)):
                name_b, families_b = prepared[j]
                for rule in CONFLICT_RULES:
                    a_has_first = rule.family_a in families_a and rule.family_b in families_b
                    b_has_first = rule.family_a in families_b and rule.family_b in families_a
                    if not (a_has_first or b_has_first):
                        continue
                    dedupe = (
                        "pair",
                        _pair_key(name_a, name_b),
                        _pair_key(rule.family_a, rule.family_b),
                    )
                    if dedupe in seen:
                        continue
                    seen.add(dedupe)
                    conflicts.append(
                        self._conflict_payload(
                            product_a=name_a,
                            product_b=name_b,
                            rule=rule,
                            arabic=arabic,
                            same_product=False,
                        )
                    )

        severity_rank = {"high": 0, "medium": 1}
        conflicts.sort(key=lambda c: severity_rank.get(c.get("severity", "medium"), 9))
        return conflicts

    def _conflict_payload(
        self,
        *,
        product_a: str,
        product_b: str,
        rule: ConflictRule,
        arabic: bool,
        same_product: bool,
    ) -> dict[str, Any]:
        family_a = _family_label(rule.family_a, "ar" if arabic else "en")
        family_b = _family_label(rule.family_b, "ar" if arabic else "en")
        reason = rule.reason_ar if arabic else rule.reason_en

        if same_product:
            if arabic:
                message = (
                    f"تنبيه: منتج «{product_a}» يجمع بين {family_a} و{family_b}؛ "
                    f"يفضّل تجنّب استخدامه مع منتجات قوية أخرى في نفس الروتين لتجنب تهيج البشرة."
                )
            else:
                message = (
                    f"Caution: «{product_a}» combines {family_a} and {family_b}; "
                    f"avoid stacking it with other strong actives in the same routine."
                )
            other_name = product_a
        else:
            if arabic:
                message = (
                    f"تنبيه: لا ينصح باستخدام هذا المنتج مع «{product_b}» "
                    f"في نفس الروتين لتجنب تهيج البشرة."
                )
            else:
                message = (
                    f"Caution: it is not recommended to use this product with «{product_b}» "
                    f"in the same routine to avoid skin irritation."
                )
            other_name = product_b

        return {
            "severity": rule.severity,
            "product_a": product_a,
            "product_b": other_name if same_product else product_b,
            "conflicting_with": other_name if not same_product else product_a,
            "family_a": family_a,
            "family_b": family_b,
            "reason": reason,
            "message": message,
            "same_product": same_product,
        }


conflict_checker_service = ConflictCheckerService()
