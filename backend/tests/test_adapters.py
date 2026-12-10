"""Category adapters: same interface, config-driven weights, no estimated numbers."""

from __future__ import annotations

from typing import Any

import pytest

from app.scoring.adapters.base import REVIEWS_FIELD
from app.scoring.adapters.electronics import ElectronicsAdapter
from app.scoring.adapters.food import FoodAdapter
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
