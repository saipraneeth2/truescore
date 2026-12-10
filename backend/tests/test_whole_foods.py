"""Single fresh foods: produce sold as itself, scored as one ingredient.

Uses the real Open Food Facts records of a bag of potatoes (with a nutrition panel), a
bag of onions and a bag of apples (without one).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.ingestion.label_photo import LabelReading, merge_label_photo
from app.ingestion.open_food_facts import map_product
from app.ingestion.whole_foods import (
    REFERENCE_KEY,
    SINGLE_FOOD_SOURCE,
    USDA_SOURCE,
    WHOLE_FOOD_KEY,
    apply_whole_food,
    load_reference,
    match_whole_food,
)
from app.scoring.config import ScoringConfig
from app.scoring.engine import compute_true_score
from app.scoring.types import BrandInput, ProductInput
from tests.factories import BASE_TIME

FIXTURES = Path(__file__).parent / "fixtures" / "open_food_facts"
POTATOES = "0777586700548"
ONIONS = "0815222010559"
APPLES = "0847473007651"


def raw_product(code: str) -> dict[str, Any]:
    data = json.loads((FIXTURES / f"product-{code}.json").read_text(encoding="utf-8"))
    product: dict[str, Any] = data["product"]
    return product


def as_input(code: str) -> ProductInput:
    source = map_product(code, raw_product(code), {})
    return ProductInput(
        product_id=code,
        name=source.name,
        category=source.category,
        subcategory=source.subcategory,
        brand=BrandInput(name=source.brand, service_resolution_rate=None, service_response_hours=None, sources=()),
        attributes=source.attributes,
        field_sources=source.field_sources,
        reviews=(),
        updated_at=BASE_TIME,
        data_source=source.data_source,
    )


def test_reference_table_is_complete_and_traceable() -> None:
    reference = load_reference()
    assert len(reference.foods) == 20
    assert len({food.fdc_id for food in reference.foods}) == 20
    for food in reference.foods:
        assert set(food.nutrition_per_100g) == {
            "energy_kcal", "protein_g", "fiber_g", "sugars_g", "saturated_fat_g", "sodium_mg",
        }
        assert food.description
        assert food.name_words


@pytest.mark.parametrize(
    ("names", "tags", "expected"),
    [
        (["Butter Gold Gourmet Potatoes"], [], "potatoes"),
        (["Onions (Bag)"], [], "onions"),
        (["Apples"], ["en:fruits", "en:apples"], "apples"),
        (["Sweet Potatoes"], [], "sweet_potatoes"),
        (["Organic Baby Carrots"], [], "carrots"),
        (["Cherry Tomatoes"], [], "tomatoes"),
        (["Navel Oranges"], [], "oranges"),
        (["Produce item"], ["en:onions"], "onions"),
    ],
)
def test_single_fresh_foods_are_recognised(names: list[str], tags: list[str], expected: str) -> None:
    food = match_whole_food(names, tags, load_reference())
    assert food is not None
    assert food.key == expected


@pytest.mark.parametrize(
    ("names", "tags"),
    [
        (["Potato Chips"], []),
        (["Onion Powder"], []),
        (["Garlic Salt"], []),
        (["Strawberry Jam"], []),
        (["Dried Apples"], ["en:apples"]),
        (["Potato & Onion Medley"], []),
        (["Iceberg Lettuce"], []),
        (["Orange Bell Peppers"], []),
        (["Mixed nuts"], []),
    ],
)
def test_processed_or_ambiguous_products_are_not(names: list[str], tags: list[str]) -> None:
    assert match_whole_food(names, tags, load_reference()) is None


def test_a_complete_package_panel_is_kept() -> None:
    attributes = map_product(POTATOES, raw_product(POTATOES), {}).attributes
    assert attributes["ingredients_text"] == "Potatoes"
    assert attributes["additives"] == []
    assert attributes[WHOLE_FOOD_KEY]["fdc_id"] == 170026
    assert REFERENCE_KEY not in attributes
    assert attributes["nutrition_per_100g"] != dict(
        next(food for food in load_reference().foods if food.key == "potatoes").nutrition_per_100g
    )


def test_reference_values_replace_a_missing_panel_whole() -> None:
    onions = next(food for food in load_reference().foods if food.key == "onions")
    attributes, sources = apply_whole_food(
        {"nutrition_per_100g": {"energy_kcal": 35.0}, "nutrition_zero_because": {"fiber_g": "x"}},
        {"nutrition_per_100g": ("Open Food Facts",)},
        onions,
    )
    # The label's lone calorie value is not mixed with the reference values.
    assert attributes["nutrition_per_100g"] == dict(onions.nutrition_per_100g)
    assert "nutrition_zero_because" not in attributes
    assert attributes[REFERENCE_KEY] == "USDA reference values for onions, raw (FDC 170000)"
    assert sources["nutrition_per_100g"] == (USDA_SOURCE,)
    assert sources["ingredients_text"] == (SINGLE_FOOD_SOURCE,)


def test_products_with_an_ingredient_list_are_left_alone() -> None:
    product = {**raw_product(ONIONS), "ingredients_text": "Onions, sodium bisulfite", "ingredients_n": 2}
    attributes = map_product(ONIONS, product, {}).attributes
    assert WHOLE_FOOD_KEY not in attributes


def test_fresh_produce_now_scores_and_says_where_the_numbers_came_from(config: ScoringConfig) -> None:
    for code in (POTATOES, ONIONS, APPLES):
        result = compute_true_score(as_input(code), config)
        assert result.status == "scored", code
        subs = {sub.key: sub for sub in result.sub_scores}
        assert subs["additive_risk"].score == 100
        assert subs["processing_level"].detail.startswith("NOVA group 1 of 4, assigned by TrueScore")

    apples = compute_true_score(as_input(APPLES), config)
    density = next(sub for sub in apples.sub_scores if sub.key == "nutrient_density")
    assert "The package has no nutrition panel; these are USDA reference values for apples, raw, with skin" in density.detail
    assert density.confidence < 1.0
    assert density.sources == (USDA_SOURCE,)


def test_a_label_photo_of_a_produce_bag_without_ingredients() -> None:
    reading = LabelReading.model_validate(
        {
            "is_food_label": True,
            "product_name": "Russet Potatoes",
            "brand": "Farm Fresh",
            "product_type": "Potatoes",
            "nutrition_basis": "per_serving",
            "serving_size_g": 148,
            "energy_kcal": 110,
            "fat_g": 0,
            "saturated_fat_g": 0,
            "carbohydrate_g": 26,
            "sugars_g": 1,
            "fiber_g": 2,
            "protein_g": 3,
            "sodium_mg": 0,
            "ingredients_text": None,
            "additive_codes": [],
            "problems": None,
        }
    )
    merged = merge_label_photo("0033383000016", None, reading, {})
    assert merged.attributes["ingredients_text"] == "Potatoes"
    assert merged.attributes["additives"] == []
    # The bag's own panel is complete, so it is used rather than the reference.
    assert REFERENCE_KEY not in merged.attributes
    assert merged.attributes["nutrition_per_100g"]["energy_kcal"] == pytest.approx(110 * 100 / 148, abs=0.001)
