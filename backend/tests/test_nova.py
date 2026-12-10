"""NOVA group from an ingredient list (used when the data source has none)."""

from __future__ import annotations

import pytest

from app.scoring.config import NovaRules, ScoringConfig
from app.scoring.nova import classify_nova, e_number, split_ingredients


@pytest.fixture()
def rules(config: ScoringConfig) -> NovaRules:
    return config.adapters.food_label.parameters.nova_from_ingredients


@pytest.mark.parametrize(
    ("ingredients", "group", "markers"),
    [
        ("Cultured pasteurized organic whole milk, organic nonfat milk.", 1, ()),
        ("Rolled oats", 1, ()),
        ("Sea salt", 2, ("salt",)),
        ("Extra virgin olive oil", 2, ("oil",)),
        ("Tomatoes, sugar, distilled vinegar, salt, onion powder", 3, ("sugar", "vinegar", "salt")),
        ("Sorbitol, gum base, glycerol, natural and artificial flavors, sucralose", 4, ("sorbitol", "flavors", "sucralose")),
        ("Tomato concentrate, high fructose corn syrup, salt, natural flavoring", 4, ("high fructose corn syrup", "flavoring")),
        ("Corn, vegetable oil, maltodextrin", 4, ("maltodextrin",)),
    ],
)
def test_groups_from_marker_words(rules: NovaRules, ingredients: str, group: int, markers: tuple[str, ...]) -> None:
    result = classify_nova(ingredients, [], rules)
    assert result is not None
    assert result.group == group
    assert result.markers == markers


@pytest.mark.parametrize(
    ("codes", "group"),
    [
        (["E330"], 3),  # acid: processed
        (["E202"], 3),  # preservative
        (["E150a"], 4),  # colour
        (["E471"], 4),  # emulsifier
        (["E955"], 4),  # sweetener
        (["E1422"], 4),  # modified starch
        (["E621"], 4),  # flavour enhancer
    ],
)
def test_additive_classes_count_as_markers(rules: NovaRules, codes: list[str], group: int) -> None:
    result = classify_nova("Milk, cultures", codes, rules)
    assert result is not None
    assert result.group == group
    assert result.markers == tuple(codes)


def test_a_culinary_ingredient_with_an_additive_is_processed_not_culinary(rules: NovaRules) -> None:
    result = classify_nova("Salt", ["E536"], rules)
    assert result is not None
    assert result.group == 3


def test_ultra_processing_wins_over_everything(rules: NovaRules) -> None:
    result = classify_nova("Sugar, salt, oil, flavour", ["E330"], rules)
    assert result is not None
    assert result.group == 4


def test_empty_ingredient_list_is_unknown(rules: NovaRules) -> None:
    assert classify_nova("  .  ", [], rules) is None


def test_ingredients_split_at_top_level_only() -> None:
    assert split_ingredients("Mozzarella (milk, cultures, salt), potato starch; cellulose.") == [
        "Mozzarella (milk, cultures, salt)",
        "potato starch",
        "cellulose",
    ]


def test_e_numbers() -> None:
    assert e_number("E340iii") == 340
    assert e_number("e1422") == 1422
    assert e_number("lecithin") is None
