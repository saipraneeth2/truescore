"""Category adapters: same interface, config-driven weights, no estimated numbers."""

from __future__ import annotations

from typing import Any

import pytest

from app.scoring.adapters.base import REVIEWS_FIELD
from app.scoring.adapters.electronics import ElectronicsAdapter
from app.scoring.adapters.food import UNRATED_RISK, FoodAdapter, FoodLabelAdapter
from app.scoring.adapters.generic import GenericAdapter
from app.scoring.adapters.registry import adapter_for
from app.scoring.authenticity import assess_reviews
from app.scoring.config import ScoringConfig
from app.scoring.types import AdapterProduct, AdapterResult, ProductInput
from tests.conftest import config_from
from tests.factories import (
    BRAND,
    brand_input,
    electronics_attributes,
    food_attributes,
    genuine_reviews,
    product,
    review,
    without,
)

GOOD = [5, 4, 5, 4, 4, 5, 3, 4, 5, 4]


def run(adapter: Any, item: ProductInput, config: ScoringConfig) -> AdapterResult:
    report = assess_reviews(item.reviews, item.brand.name, config.authenticity)
    result: AdapterResult = adapter.score_product(AdapterProduct(product=item, reviews=report))
    return result


def by_key(result: AdapterResult) -> dict[str, Any]:
    return {sub.key: sub for sub in result.sub_scores}


def valued_reviews(ratings: list[int]) -> list[Any]:
    """Genuine reviews where every other one says something about value."""
    base = genuine_reviews(ratings)
    texts = [f"{item.body} Worth the money." if index % 2 else item.body for index, item in enumerate(base)]
    return genuine_reviews(ratings, texts=texts)


def test_registry_routes_categories(config: ScoringConfig) -> None:
    assert isinstance(adapter_for("food", config), FoodAdapter)
    assert isinstance(adapter_for("electronics", config), ElectronicsAdapter)
    assert isinstance(adapter_for("personal_care", config), GenericAdapter)
    assert isinstance(adapter_for("garden_tools", config), GenericAdapter)


def test_registry_routes_data_sources_before_categories(config: ScoringConfig) -> None:
    assert isinstance(adapter_for("food", config, "open_food_facts"), FoodLabelAdapter)
    assert isinstance(adapter_for("food", config, "demo"), FoodAdapter)
    assert isinstance(adapter_for("electronics", config, "some_other_feed"), ElectronicsAdapter)


@pytest.mark.parametrize("category", ["food", "electronics", "personal_care"])
def test_every_adapter_reports_the_same_shape(config: ScoringConfig, category: str) -> None:
    attributes = {"food": food_attributes(), "electronics": electronics_attributes()}.get(category, {})
    item = product(category, attributes, valued_reviews(GOOD))
    result = run(adapter_for(category, config), item, config)
    assert result.sub_scores
    assert set(result.weights) == {sub.key for sub in result.sub_scores}
    assert sum(result.weights.values()) == pytest.approx(1.0)
    assert result.total is not None and 0 <= result.total <= 100
    assert 0 < result.confidence <= 1
    assert result.missing_fields == ()
    expected = sum(sub.score * sub.weight for sub in result.sub_scores if sub.score is not None)
    assert result.total == pytest.approx(expected)


# --- Food ---------------------------------------------------------------------------


def test_food_sub_scores_follow_the_config(config: ScoringConfig) -> None:
    result = run(FoodAdapter(config.adapters.food), product("food", food_attributes(), genuine_reviews(GOOD)), config)
    subs = by_key(result)
    params = config.adapters.food.parameters
    assert subs["additive_risk"].score == 100 - params.additive_risk_penalty["low"] - params.additive_risk_penalty["high"]
    assert subs["processing_level"].score == params.nova_scores[3]
    # 50 + protein 25 + fibre 10 - sugars 12 - sat fat 8 - sodium 10 - energy 9
    assert subs["nutrient_density"].score == pytest.approx(46.0)
    assert subs["allergen_clarity"].score == 100
    assert subs["serving_size_honesty"].score == 100
    assert subs["additive_risk"].sources == ("Manufacturer label",)


def test_food_without_ingredients_has_no_total(config: ScoringConfig) -> None:
    item = product("food", without(food_attributes(), "ingredients"), genuine_reviews(GOOD))
    result = run(FoodAdapter(config.adapters.food), item, config)
    assert result.total is None
    assert result.missing_fields == ("ingredients",)
    subs = by_key(result)
    assert subs["ingredient_quality"].score is None
    assert subs["additive_risk"].score is not None  # what can be measured still is


def test_food_names_each_missing_nutrient(config: ScoringConfig) -> None:
    attributes = food_attributes()
    del attributes["nutrition_per_100g"]["sodium_mg"]
    result = run(FoodAdapter(config.adapters.food), product("food", attributes, genuine_reviews(GOOD)), config)
    assert result.total is None
    assert result.missing_fields == ("nutrition_per_100g.sodium_mg",)


def test_food_serving_that_does_not_add_up_is_penalized(config: ScoringConfig) -> None:
    attributes = food_attributes() | {"serving_size_g": 20, "servings_per_container": 10, "net_weight_g": 300}
    result = run(FoodAdapter(config.adapters.food), product("food", attributes, genuine_reviews(GOOD)), config)
    params = config.adapters.food.parameters
    expected = 100 * min(1.0, (20 / 30) / params.serving_fair_ratio) - params.serving_mismatch_penalty
    assert by_key(result)["serving_size_honesty"].score == pytest.approx(round(expected, 1))


def test_zero_weight_sub_score_is_optional(config: ScoringConfig, raw_weights: dict[str, Any]) -> None:
    raw_weights["adapters"]["food"]["sub_scores"]["allergen_clarity"]["weight"] = 0
    relaxed = config_from(raw_weights)
    item = product("food", without(food_attributes(), "allergen_statement"), genuine_reviews(GOOD))
    result = run(FoodAdapter(relaxed.adapters.food), item, relaxed)
    assert result.total is not None
    assert by_key(result)["allergen_clarity"].weight == 0


# --- Electronics -------------------------------------------------------------------


def test_electronics_sub_scores(config: ScoringConfig) -> None:
    result = run(
        ElectronicsAdapter(config.adapters.electronics),
        product("electronics", electronics_attributes(), genuine_reviews(GOOD)),
        config,
    )
    subs = by_key(result)
    assert subs["benchmarks"].score == pytest.approx(80.0)
    assert subs["benchmarks"].confidence == 1.0
    assert set(subs["benchmarks"].sources) >= {"Lab One", "Lab Two"}
    assert subs["repairability"].score == pytest.approx(60.0)
    assert subs["reliability"].score == 100
    assert subs["build_quality"].score == pytest.approx((85 + 70) / 2)


def test_failure_reports_in_weighted_reviews_lower_reliability(config: ScoringConfig) -> None:
    complaints = [
        "The phone overheats whenever I play games for longer than ten minutes.",
        "Mine stopped working after a month and support was slow to answer.",
        "Screen developed a dead pixel in week two, otherwise it is quick.",
    ]
    texts = [complaints[index] if index < 3 else None for index in range(len(GOOD))]
    reviews = [
        review(f"r{index}", rating, text=text) if text else review(f"r{index}", rating)
        for index, (rating, text) in enumerate(zip(GOOD, texts))
    ]
    result = run(
        ElectronicsAdapter(config.adapters.electronics),
        product("electronics", electronics_attributes(), reviews),
        config,
    )
    ceiling = config.adapters.electronics.parameters.failure_share_ceiling
    assert by_key(result)["reliability"].score == pytest.approx(100 * (1 - min(1.0, 0.3 / ceiling)))


def test_electronics_without_benchmarks_has_no_total(config: ScoringConfig) -> None:
    item = product("electronics", without(electronics_attributes(), "benchmarks"), genuine_reviews(GOOD))
    result = run(ElectronicsAdapter(config.adapters.electronics), item, config)
    assert result.total is None
    assert "benchmarks" in result.missing_fields


def test_unknown_component_tier_is_reported_not_guessed(config: ScoringConfig) -> None:
    attributes = electronics_attributes()
    attributes["components"]["panel"] = "mystery"
    result = run(ElectronicsAdapter(config.adapters.electronics), product("electronics", attributes, genuine_reviews(GOOD)), config)
    assert result.total is None
    assert result.missing_fields == ("components.panel",)


# --- Generic fallback -------------------------------------------------------------


def value_reviews() -> list[Any]:
    texts = [
        "Honestly worth the money, lasts for months.",
        "Not worth it at this price, it is overpriced.",
        "Great value and the scent is lovely.",
        "Good value for a big bottle, would buy again.",
        "A bargain compared with the salon brands.",
        "Works fine, nothing special about it at all.",
    ]
    return [review(f"v{index}", 4, text=text) for index, text in enumerate(texts)]


def test_generic_value_for_money_counts_negations_once(config: ScoringConfig) -> None:
    result = run(GenericAdapter(config.adapters.generic), product("personal_care", {}, value_reviews()), config)
    value = by_key(result)["value_for_money"]
    assert value.score == pytest.approx(80.0)  # 4 positive, 1 negative ("not worth it" is not also "worth it")


def test_generic_without_brand_service_has_no_total(config: ScoringConfig) -> None:
    item = product(
        "personal_care", {}, value_reviews(), brand=brand_input(resolution=None, response_hours=None)
    )
    result = run(GenericAdapter(config.adapters.generic), item, config)
    assert result.total is None
    assert result.missing_fields == ("brand.service_resolution_rate", "brand.service_response_hours")


def test_generic_needs_enough_authentic_reviews(config: ScoringConfig) -> None:
    item = product("personal_care", {}, genuine_reviews([5, 5, 4]))
    result = run(GenericAdapter(config.adapters.generic), item, config)
    assert result.total is None
    assert REVIEWS_FIELD in result.missing_fields
    assert by_key(result)["real_user_score"].score is None


def test_brand_name_drives_single_brand_signal(config: ScoringConfig) -> None:
    loyal = [review(f"l{i}", 5, total_reviews=10, brand_reviews=10) for i in range(6)]
    report = assess_reviews(loyal, BRAND, config.authenticity)
    assert report.down_weighted_count == 6
    other = assess_reviews(loyal, "Some other brand", config.authenticity)
    assert other.down_weighted_count == 0


# --- Food, label only -----------------------------------------------------------------


def label_attributes() -> dict[str, Any]:
    return {
        key: value
        for key, value in food_attributes().items()
        if key in {"additives", "nova_group", "nutrition_per_100g"}
    }


def test_label_method_scores_only_label_data_and_ignores_reviews(config: ScoringConfig) -> None:
    adapter = FoodLabelAdapter(config.adapters.food_label)
    result = run(adapter, product("food", label_attributes(), []), config)
    assert [sub.key for sub in result.sub_scores] == ["additive_risk", "processing_level", "nutrient_density"]
    assert result.total is not None
    assert result.missing_fields == ()
    assert adapter.uses_reviews is False
    # Same measurements as the full Food method for the same label data.
    full = by_key(run(FoodAdapter(config.adapters.food), product("food", food_attributes(), genuine_reviews(GOOD)), config))
    for sub in result.sub_scores:
        assert sub.score == full[sub.key].score


def test_label_method_counts_unrated_additives_as_the_configured_tier(config: ScoringConfig) -> None:
    attributes = label_attributes()
    attributes["additives"] = [
        {"code": "E322", "name": "Lecithins", "risk": UNRATED_RISK},
        {"code": "E212", "name": "Potassium benzoate", "risk": "high"},
    ]
    sub = by_key(run(FoodLabelAdapter(config.adapters.food_label), product("food", attributes, []), config))["additive_risk"]
    assert sub.score == 100 - 5 - 35
    assert "1 has no EFSA rating and counts as low-risk" in sub.detail


def test_unrated_tier_comes_from_the_config(raw_weights: dict[str, Any]) -> None:
    raw_weights["adapters"]["food_label"]["parameters"]["unrated_additive_risk"] = "moderate"
    config = config_from(raw_weights)
    attributes = label_attributes()
    attributes["additives"] = [{"code": "E471", "name": "Mono- and diglycerides", "risk": UNRATED_RISK}]
    sub = by_key(run(FoodLabelAdapter(config.adapters.food_label), product("food", attributes, []), config))["additive_risk"]
    assert sub.score == 100 - 15


def test_full_food_method_treats_an_unrated_additive_as_missing(config: ScoringConfig) -> None:
    attributes = food_attributes()
    attributes["additives"] = [{"code": "E471", "name": "Mono- and diglycerides", "risk": UNRATED_RISK}]
    result = run(FoodAdapter(config.adapters.food), product("food", attributes, genuine_reviews(GOOD)), config)
    assert result.total is None
    assert "additives.E471.risk" in result.missing_fields


@pytest.mark.parametrize(
    ("drop", "missing"),
    [
        ("nova_group", "nova_group"),
        ("additives", "additives"),
        ("nutrition_per_100g", "nutrition_per_100g"),
    ],
)
def test_label_method_never_estimates_missing_label_data(config: ScoringConfig, drop: str, missing: str) -> None:
    result = run(FoodLabelAdapter(config.adapters.food_label), product("food", without(label_attributes(), drop), []), config)
    assert result.total is None
    assert missing in result.missing_fields


def test_label_method_gives_no_points_for_a_blank_bonus_nutrient(config: ScoringConfig) -> None:
    adapter = FoodLabelAdapter(config.adapters.food_label)
    full = by_key(run(adapter, product("food", label_attributes(), []), config))["nutrient_density"]
    attributes = label_attributes()
    nutrition = dict(attributes["nutrition_per_100g"])
    del nutrition["fiber_g"]
    attributes["nutrition_per_100g"] = nutrition
    result = run(adapter, product("food", attributes, []), config)
    sub = by_key(result)["nutrient_density"]
    assert result.total is not None
    # 2 g fibre was worth 10 points; without it the score is lower, never higher.
    assert sub.score == pytest.approx(full.score - 10)
    assert "No fiber listed, so no points for it." in sub.detail


@pytest.mark.parametrize("nutrient", ["sugars_g", "saturated_fat_g", "sodium_mg", "energy_kcal"])
def test_label_method_never_treats_a_blank_penalty_nutrient_as_zero(config: ScoringConfig, nutrient: str) -> None:
    attributes = label_attributes()
    nutrition = dict(attributes["nutrition_per_100g"])
    del nutrition[nutrient]
    attributes["nutrition_per_100g"] = nutrition
    result = run(FoodLabelAdapter(config.adapters.food_label), product("food", attributes, []), config)
    assert result.total is None
    assert result.missing_fields == (f"nutrition_per_100g.{nutrient}",)


def test_full_food_method_still_requires_every_nutrient(config: ScoringConfig) -> None:
    attributes = food_attributes()
    nutrition = dict(attributes["nutrition_per_100g"])
    del nutrition["fiber_g"]
    attributes["nutrition_per_100g"] = nutrition
    result = run(FoodAdapter(config.adapters.food), product("food", attributes, genuine_reviews(GOOD)), config)
    assert result.total is None
    assert "nutrition_per_100g.fiber_g" in result.missing_fields


def test_logical_zeros_are_explained_in_the_detail(config: ScoringConfig) -> None:
    attributes = label_attributes()
    attributes["nutrition_zero_because"] = {"saturated_fat_g": "total fat is 0 g"}
    sub = by_key(run(FoodLabelAdapter(config.adapters.food_label), product("food", attributes, []), config))["nutrient_density"]
    assert "Saturated fat counted as 0 because total fat is 0 g." in sub.detail


def test_label_method_assigns_nova_from_ingredients_when_the_source_has_none(config: ScoringConfig) -> None:
    adapter = FoodLabelAdapter(config.adapters.food_label)
    attributes = without(label_attributes(), "nova_group")
    attributes["ingredients_text"] = "Cultured pasteurized whole milk, live cultures"
    attributes["additives"] = []
    sub = by_key(run(adapter, product("food", attributes, []), config))["processing_level"]
    assert sub.score == config.adapters.food_label.parameters.nova_scores[1]
    assert sub.confidence < 1.0
    assert sub.detail == "NOVA group 1 of 4, assigned by TrueScore from the ingredient list (no processing markers found)."

    attributes["ingredients_text"] = "Water, sugar, natural flavors, sucralose"
    sub = by_key(run(adapter, product("food", attributes, []), config))["processing_level"]
    assert sub.score == config.adapters.food_label.parameters.nova_scores[4]
    assert "(flavors, sucralose)" in sub.detail

    # A group from the data source always wins over the classifier.
    attributes["nova_group"] = 2
    sub = by_key(run(adapter, product("food", attributes, []), config))["processing_level"]
    assert sub.detail == "NOVA group 2 of 4."


def test_full_food_method_never_classifies_nova_itself(config: ScoringConfig) -> None:
    attributes = without(food_attributes(), "nova_group")
    attributes["ingredients_text"] = "Whole oats"
    result = run(FoodAdapter(config.adapters.food), product("food", attributes, genuine_reviews(GOOD)), config)
    assert "nova_group" in result.missing_fields
