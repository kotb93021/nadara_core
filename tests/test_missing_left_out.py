"""PROMPT 30 Part B — missing understands left-out products."""

from __future__ import annotations

from lib.services.owned_products_eligibility import (
    build_missing_entries,
    partition_owned_products,
)


class _Scan:
    def __init__(
        self,
        scan_id: int,
        *,
        safety_score: int = 8,
        skin_ok: bool = True,
        harmful: list | None = None,
        ingredients: str = "Aqua",
        product_category: str | None = None,
        label: str = "",
    ):
        self.scan_id = scan_id
        self.safety_score = safety_score
        self.skin_type_compatibility = skin_ok
        self.harmful_ingredients = harmful or []
        self.ingredients_text = ingredients
        self.product_category = product_category
        self._label = label


def test_sunscreen_failed_scan_left_out_by_scan():
    good_cleanser = _Scan(1, ingredients="PRODUCT: Foam Cleanser\nAqua", label="Foam Cleanser")
    bad_spf = _Scan(
        2,
        safety_score=3,
        skin_ok=False,
        harmful=[{"name": "Alcohol", "reason": "drying"}],
        ingredients="PRODUCT: Daily SPF Cream\nAlcohol Denat",
        product_category="sun_care",
        label="Daily SPF Cream",
    )
    moist = _Scan(
        3,
        ingredients="PRODUCT: Soft Moisturizer\nGlycerin",
        label="Soft Moisturizer",
    )

    def match(name: str):
        for s in (good_cleanser, bad_spf, moist):
            if s._label in name or name in s.ingredients_text:
                return s
        return None

    def stored(name, scan):
        return getattr(scan, "product_category", None)

    # 55B: a red scan stays routine-eligible; this SPF is left out because it
    # hits her declared allergy (still a "left out by scan" case).
    out = partition_owned_products(
        ["Foam Cleanser", "Daily SPF Cream", "Soft Moisturizer"],
        match_scan=match,
        stored_category_for=stored,
        allergies=["alcohol denat"],
    )
    assert 2 in out["excluded_ids"]
    missing = build_missing_entries(
        set(out["present_categories"]),
        unknown_count=int(out["unknown_count"]),
        language="en",
        skin_type="oily",
        excluded_products=out["excluded_products"],
    )
    by_key = {m["key"]: m for m in missing}
    assert "sun_care" in by_key
    assert by_key["sun_care"]["reason_code"] == "left_out_by_scan"
    assert by_key["sun_care"]["left_out_ids"] == [2]
    assert "left out" in by_key["sun_care"]["reason_short"].lower() or "scan" in by_key[
        "sun_care"
    ]["reason_short"].lower()


def test_nothing_owned_none_owned():
    missing = build_missing_entries(
        set(),
        unknown_count=0,
        language="en",
        excluded_products=[],
    )
    assert {m["key"] for m in missing} >= {"cleansers_removers", "moisturizers_barrier", "sun_care"}
    for m in missing:
        assert m["reason_code"] == "none_owned"
        assert m["left_out_ids"] == []
        assert m["required"] is True
        assert "guidance" in m


def test_unknown_product_present_maybe_unknown():
    missing = build_missing_entries(
        {"cleansers_removers"},
        unknown_count=2,
        language="en",
        excluded_products=[],
    )
    by_key = {m["key"]: m for m in missing}
    assert by_key["sun_care"]["reason_code"] == "maybe_unknown"
    assert by_key["sun_care"]["uncertain"] is True


def test_unscanned_names_returned():
    good = _Scan(10, ingredients="PRODUCT: Foam Cleanser\nAqua", label="Foam Cleanser")

    def match(name: str):
        if "Foam" in name:
            return good
        return None

    out = partition_owned_products(
        ["Foam Cleanser", "Mystery Serum", "Mystery Oil"],
        match_scan=match,
    )
    assert out["unscanned_count"] == 2
    assert out["unscanned_names"] == ["Mystery Serum", "Mystery Oil"]
    # Legacy fields unchanged.
    assert "excluded_ids" in out
    assert "excluded_count" in out
    assert "eligible_names" in out


def test_legacy_missing_fields_still_present():
    missing = build_missing_entries(
        {"cleansers_removers", "moisturizers_barrier"},
        unknown_count=0,
        language="ar",
        excluded_products=[],
    )
    assert len(missing) == 1
    m = missing[0]
    for key in ("key", "required", "reason_short", "guidance", "uncertain"):
        assert key in m
    assert "reason_code" in m
    assert "left_out_ids" in m
