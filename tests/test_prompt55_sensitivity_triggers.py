"""PROMPT 55A Step 2 — deterministic trigger matching (red first)."""

from __future__ import annotations

import pytest

from lib.services.sensitivity_triggers import (
    match_triggers,
    normalize_inci_token,
)


def _codes(hits):
    return sorted({h["code"] for h in hits})


def _ingredients(hits):
    return [h["ingredient"] for h in hits]


@pytest.mark.parametrize(
    "text,triggers,expect_code",
    [
        ("Aqua, Parfum, Glycerin", ["fragrance"], "fragrance"),
        ("Parfum (Fragrance)", ["fragrance"], "fragrance"),
        ("Linalool, Limonene", ["fragrance"], "fragrance"),
        ("Aqua, L-Ascorbic Acid, Glycerin", ["vitamin_c"], "vitamin_c"),
        ("Sodium Ascorbyl Phosphate", ["vitamin_c"], "vitamin_c"),
        ("Retinol, Glycerin", ["retinoids"], "retinoids"),
        ("Retinyl Palmitate / Retinyl Acetate", ["retinoids"], "retinoids"),
        ("Glycolic Acid, Aqua", ["acids"], "acids"),
        ("Salicylic Acid", ["acids"], "acids"),
        ("Betaine Salicylate", ["acids"], "acids"),
        ("Lavandula Angustifolia Oil", ["essential_oils"], "essential_oils"),
        ("Citrus Limon Peel Oil", ["essential_oils"], "essential_oils"),
        ("Melaleuca Alternifolia Leaf Oil", ["essential_oils"], "essential_oils"),
    ],
)
def test_positive_matches(text, triggers, expect_code):
    hits = match_triggers(text, triggers)
    assert expect_code in _codes(hits), hits


@pytest.mark.parametrize(
    "text,triggers",
    [
        ("Benzyl Alcohol, Aqua", ["fragrance"]),
        ("Citric Acid, Sodium Citrate", ["acids"]),
        ("Sodium Lactate, Aqua", ["acids"]),
        ("Simmondsia Chinensis Seed Oil", ["essential_oils"]),
        ("Olea Europaea Fruit Oil", ["essential_oils"]),
        ("Prunus Amygdalus Dulcis Oil", ["essential_oils"]),
        ("Helianthus Annuus Seed Oil", ["essential_oils"]),
        ("Argania Spinosa Kernel Oil", ["essential_oils"]),
        ("Cocos Nucifera Oil", ["essential_oils"]),
        ("Butyrospermum Parkii Butter", ["essential_oils"]),
        ("Vitis Vinifera Seed Oil", ["essential_oils"]),
        ("Rosa Canina Fruit Oil", ["essential_oils"]),
        ("Squalane", ["essential_oils"]),
        ("Mineral Oil", ["essential_oils"]),
        ("Citrus Fruit Extract", ["essential_oils"]),
        ("Citric Acid", ["essential_oils"]),
        ("Aqua, Glycerin, Niacinamide", ["fragrance", "vitamin_c", "retinoids", "acids", "essential_oils"]),
    ],
)
def test_negative_matches(text, triggers):
    hits = match_triggers(text, triggers)
    assert hits == [], hits


def test_unselected_group_is_ignored():
    hits = match_triggers("Parfum, Retinol", ["vitamin_c"])
    assert hits == []


def test_multiple_triggers_can_hit():
    hits = match_triggers("Parfum, Retinol, Glycolic Acid", ["fragrance", "retinoids", "acids"])
    assert _codes(hits) == ["acids", "fragrance", "retinoids"]


def test_normalize_strips_parentheses_and_case():
    assert "parfum fragrance" in normalize_inci_token("Parfum (Fragrance)")
