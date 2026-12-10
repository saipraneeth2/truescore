"""Food adapter: additives, processing, nutrients, ingredients, allergens, serving size,
and the authenticity-weighted Real User Score.

Expected product attributes:
    additives: [{code, name, risk: high|moderate|low}]   (an empty list means none)
    nova_group: 1-4
    nutrition_per_100g: {energy_kcal, protein_g, fiber_g, sugars_g, saturated_fat_g, sodium_mg}
    ingredients: [{name, whole_food: bool, origin: str|null, organic: bool}]  (label order)
    allergen_statement: complete|partial|absent
    allergens: [str]
    serving_size_g, reference_serving_g
    net_weight_g, servings_per_container   (optional; used to check the pack adds up)
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Any

from app.scoring.adapters.base import (
    Measurement,
    clamp,
    combine,
    describe_missing,
    field_sources,
    real_user_measurement,
)
from app.scoring.adapters.values import number
from app.scoring.config import FoodAdapterConfig
from app.scoring.types import AdapterProduct, AdapterResult, ProductInput


def _pretty(nutrient: str) -> str:
    for suffix in ("_kcal", "_mg", "_g"):
        if nutrient.endswith(suffix):
            nutrient = nutrient[: -len(suffix)]
    return nutrient.replace("_", " ")


class FoodAdapter:
    key = "food"

    def __init__(self, config: FoodAdapterConfig) -> None:
        self.config = config
        self.label = config.label
        self.params = config.parameters

    def score_product(self, product: AdapterProduct) -> AdapterResult:
        item = product.product
        measurements = {
            "additive_risk": self._additive_risk(item),
            "processing_level": self._processing_level(item),
            "nutrient_density": self._nutrient_density(item),
            "ingredient_quality": self._ingredient_quality(item),
            "allergen_clarity": self._allergen_clarity(item),
            "serving_size_honesty": self._serving_size_honesty(item),
            "real_user_score": real_user_measurement(product),
        }
        return combine(self.config.sub_scores, FoodAdapterConfig.expected_sub_scores, measurements)

    def _additive_risk(self, item: ProductInput) -> Measurement:
        sources = field_sources(item, "additives")
        additives = item.attributes.get("additives")
        if not isinstance(additives, list):
            return Measurement.missing(["additives"], describe_missing(["additives"]), sources)
        penalties = self.params.additive_risk_penalty
        tiers: Counter[str] = Counter()
        missing: list[str] = []
        penalty = 0.0
        for index, additive in enumerate(additives):
            if not isinstance(additive, Mapping):
                missing.append(f"additives[{index}]")
                continue
            risk = additive.get("risk")
            if not isinstance(risk, str) or risk not in penalties:
                missing.append(f"additives.{additive.get('code', index)}.risk")
                continue
            tiers[risk] += 1
            penalty += penalties[risk]
        if missing:
            return Measurement.missing(missing, describe_missing(missing), sources)
        if not additives:
            detail = "No additives or preservatives listed."
        else:
            parts = [f"{tiers[tier]} {tier}-risk" for tier in penalties if tiers[tier]]
            detail = f"{len(additives)} additives ({', '.join(parts)}): -{penalty:g} points."
        return Measurement(clamp(100.0 - penalty), 1.0, sources, (), detail)

    def _processing_level(self, item: ProductInput) -> Measurement:
        sources = field_sources(item, "nova_group")
        group = item.attributes.get("nova_group")
        if not isinstance(group, int) or isinstance(group, bool) or group not in self.params.nova_scores:
            return Measurement.missing(["nova_group"], describe_missing(["nova_group"]), sources)
        return Measurement(
            self.params.nova_scores[group], 1.0, sources, (), f"NOVA group {group} of 4."
        )

    def _nutrient_density(self, item: ProductInput) -> Measurement:
        sources = field_sources(item, "nutrition_per_100g")
        nutrition = item.attributes.get("nutrition_per_100g")
        if not isinstance(nutrition, Mapping):
            return Measurement.missing(
                ["nutrition_per_100g"], describe_missing(["nutrition_per_100g"]), sources
            )
        rules = {**self.params.nutrient_positive, **self.params.nutrient_negative}
        values: dict[str, float] = {}
        missing: list[str] = []
        for nutrient in rules:
            value = number(nutrition.get(nutrient))
            if value is None or value < 0:
                missing.append(f"nutrition_per_100g.{nutrient}")
            else:
                values[nutrient] = value
        if missing:
            return Measurement.missing(missing, describe_missing(missing), sources)
        gained = sum(
            min(rule.cap, values[name] * rule.points_per_unit)
            for name, rule in self.params.nutrient_positive.items()
        )
        lost = sum(
            min(rule.cap, values[name] * rule.points_per_unit)
            for name, rule in self.params.nutrient_negative.items()
        )
        detail = (
            f"+{gained:.0f} from {', '.join(_pretty(n) for n in self.params.nutrient_positive)}; "
            f"-{lost:.0f} from {', '.join(_pretty(n) for n in self.params.nutrient_negative)} (per 100 g)."
        )
        return Measurement(clamp(self.params.nutrient_base + gained - lost), 1.0, sources, (), detail)

    def _ingredient_quality(self, item: ProductInput) -> Measurement:
        sources = field_sources(item, "ingredients")
        ingredients = item.attributes.get("ingredients")
        if not isinstance(ingredients, list) or not ingredients:
            return Measurement.missing(["ingredients"], describe_missing(["ingredients"]), sources)
        entries: list[Mapping[str, Any]] = []
        missing: list[str] = []
        for index, ingredient in enumerate(ingredients):
            if isinstance(ingredient, Mapping) and isinstance(ingredient.get("name"), str):
                entries.append(ingredient)
            else:
                missing.append(f"ingredients[{index}]")
        if missing:
            return Measurement.missing(missing, describe_missing(missing), sources)

        params = self.params
        position_weights = [params.ingredient_position_decay**index for index in range(len(entries))]
        total_position = sum(position_weights)

        def weighted_share(flag: str) -> float:
            return (
                sum(w for w, entry in zip(position_weights, entries) if bool(entry.get(flag)))
                / total_position
            )

        whole = weighted_share("whole_food")
        origin = weighted_share("origin")
        organic = weighted_share("organic")
        blend = (
            params.ingredient_whole_food_weight * whole
            + params.ingredient_origin_weight * origin
            + params.ingredient_organic_weight * organic
        ) / (
            params.ingredient_whole_food_weight
            + params.ingredient_origin_weight
            + params.ingredient_organic_weight
        )
        counts = (
            sum(1 for entry in entries if entry.get("whole_food")),
            sum(1 for entry in entries if entry.get("origin")),
            sum(1 for entry in entries if entry.get("organic")),
        )
        detail = (
            f"{len(entries)} ingredients: {counts[0]} whole-food, "
            f"{counts[1]} with disclosed origin, {counts[2]} organic."
        )
        return Measurement(100.0 * blend, 1.0, sources, (), detail)

    def _allergen_clarity(self, item: ProductInput) -> Measurement:
        sources = field_sources(item, "allergen_statement", "allergens")
        statement = item.attributes.get("allergen_statement")
        scores = self.params.allergen_statement_scores
        if not isinstance(statement, str) or statement not in scores:
            return Measurement.missing(
                ["allergen_statement"], describe_missing(["allergen_statement"]), sources
            )
        allergens = item.attributes.get("allergens")
        declared = (
            ", ".join(str(a) for a in allergens)
            if isinstance(allergens, list) and allergens
            else "none"
        )
        detail = f"Allergen statement is {statement}; declared allergens: {declared}."
        return Measurement(scores[statement], 1.0, sources, (), detail)

    def _serving_size_honesty(self, item: ProductInput) -> Measurement:
        sources = field_sources(item, "serving_size_g", "reference_serving_g")
        serving = number(item.attributes.get("serving_size_g"))
        reference = number(item.attributes.get("reference_serving_g"))
        missing = [
            name
            for name, value in (("serving_size_g", serving), ("reference_serving_g", reference))
            if value is None or value <= 0
        ]
        if missing or serving is None or reference is None:
            return Measurement.missing(missing, describe_missing(missing), sources)
        params = self.params
        ratio = serving / reference
        score = 100.0 * min(1.0, ratio / params.serving_fair_ratio)
        detail = f"Declared serving {serving:g} g against a {reference:g} g reference ({ratio:.0%})."
        net = number(item.attributes.get("net_weight_g"))
        servings = number(item.attributes.get("servings_per_container"))
        if net is not None and servings is not None and net > 0 and servings > 0:
            deviation = abs(serving * servings - net) / net
            if deviation > params.serving_mismatch_tolerance:
                score -= params.serving_mismatch_penalty
                detail += (
                    f" Servings add up to {serving * servings:g} g but the pack holds {net:g} g "
                    f"(-{params.serving_mismatch_penalty:g})."
                )
        return Measurement(clamp(score), 1.0, sources, (), detail)
