"""Food adapters.

FoodAdapter: additives, processing, nutrients, ingredients, allergens, serving size, and
the authenticity-weighted Real User Score.

FoodLabelAdapter: the label-only method for sources that carry label data but no
reviews. It measures additives, processing and nutrients exactly as FoodAdapter does,
except that an additive with no official risk rating counts as a configured tier.

Expected product attributes:
    additives: [{code, name, risk: high|moderate|low|unrated}]   (an empty list means none)
    nova_group: 1-4
    nutrition_per_100g: {energy_kcal, protein_g, fiber_g, sugars_g, saturated_fat_g, sodium_mg}
    ingredients: [{name, whole_food: bool, origin: str|null, organic: bool}]  (label order)
    ingredients_text: str   (label-only method: classifies NOVA when nova_group is absent)
    nutrition_zero_because: {nutrient: reason}   (values set to 0 by a label rule, e.g.
        saturated fat when total fat is 0 g; shown in the detail)
    nutrition_reference: str   (set when the nutrients are reference values for the food,
        e.g. USDA values for raw onions, not this package's label; shown in the detail)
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
from app.scoring.config import FoodAdapterConfig, FoodLabelAdapterConfig, NovaRules, NutrientRule
from app.scoring.nova import classify_nova
from app.scoring.types import AdapterProduct, AdapterResult, ProductInput

# The risk an ingestion source records for an additive that has no official rating.
UNRATED_RISK = "unrated"


def _pretty(nutrient: str) -> str:
    for suffix in ("_kcal", "_mg", "_g"):
        if nutrient.endswith(suffix):
            nutrient = nutrient[: -len(suffix)]
    return nutrient.replace("_", " ")


def measure_additive_risk(
    item: ProductInput, penalties: Mapping[str, float], unrated_as: str | None
) -> Measurement:
    """100 minus each additive's penalty by risk tier. With ``unrated_as`` None, an
    unrated additive is missing data; otherwise it counts as that tier."""
    sources = field_sources(item, "additives")
    additives = item.attributes.get("additives")
    if not isinstance(additives, list):
        return Measurement.missing(["additives"], describe_missing(["additives"]), sources)
    tiers: Counter[str] = Counter()
    missing: list[str] = []
    penalty = 0.0
    unrated = 0
    for index, additive in enumerate(additives):
        if not isinstance(additive, Mapping):
            missing.append(f"additives[{index}]")
            continue
        risk = additive.get("risk")
        if risk == UNRATED_RISK and unrated_as is not None:
            unrated += 1
            risk = unrated_as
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
        noun = "additive" if len(additives) == 1 else "additives"
        detail = f"{len(additives)} {noun} ({', '.join(parts)}): -{penalty:g} points."
        if unrated:
            verb = "has" if unrated == 1 else "have"
            counts = "counts" if unrated == 1 else "count"
            detail += f" {unrated} {verb} no EFSA rating and {counts} as {unrated_as}-risk."
    return Measurement(clamp(100.0 - penalty), 1.0, sources, (), detail)


# Confidence of a NOVA group TrueScore derived from the ingredient list itself, below a
# group the data source assigned.
CLASSIFIED_NOVA_CONFIDENCE = 0.8
# Confidence of nutrients taken from reference values for the food rather than from
# the package's own label.
REFERENCE_NUTRITION_CONFIDENCE = 0.8


def measure_processing_level(
    item: ProductInput, nova_scores: Mapping[int, float], rules: NovaRules | None = None
) -> Measurement:
    """The source's NOVA group; failing that (and given rules), the group TrueScore
    assigns from the ingredient list."""
    sources = field_sources(item, "nova_group")
    group = item.attributes.get("nova_group")
    if isinstance(group, int) and not isinstance(group, bool) and group in nova_scores:
        return Measurement(nova_scores[group], 1.0, sources, (), f"NOVA group {group} of 4.")
    ingredients = item.attributes.get("ingredients_text")
    if rules is not None and isinstance(ingredients, str):
        additives = item.attributes.get("additives")
        codes = [
            str(additive.get("code", ""))
            for additive in (additives if isinstance(additives, list) else [])
            if isinstance(additive, Mapping)
        ]
        classified = classify_nova(ingredients, codes, rules)
        if classified is not None and classified.group in nova_scores:
            why = ", ".join(classified.markers[:4]) if classified.markers else "no processing markers found"
            detail = (
                f"NOVA group {classified.group} of 4, assigned by TrueScore from the ingredient list ({why})."
            )
            return Measurement(
                nova_scores[classified.group],
                CLASSIFIED_NOVA_CONFIDENCE,
                field_sources(item, "ingredients_text"),
                (),
                detail,
            )
    return Measurement.missing(["nova_group"], describe_missing(["nova_group"]), sources)


def measure_nutrient_density(
    item: ProductInput,
    base: float,
    positive: Mapping[str, NutrientRule],
    negative: Mapping[str, NutrientRule],
) -> Measurement:
    sources = field_sources(item, "nutrition_per_100g")
    nutrition = item.attributes.get("nutrition_per_100g")
    if not isinstance(nutrition, Mapping):
        return Measurement.missing(
            ["nutrition_per_100g"], describe_missing(["nutrition_per_100g"]), sources
        )
    rules = {**positive, **negative}
    values: dict[str, float] = {}
    missing: list[str] = []
    unlisted: list[str] = []
    for nutrient, rule in rules.items():
        value = number(nutrition.get(nutrient))
        if value is not None and value >= 0:
            values[nutrient] = value
        elif rule.required:
            missing.append(f"nutrition_per_100g.{nutrient}")
        else:
            unlisted.append(nutrient)
    if missing:
        return Measurement.missing(missing, describe_missing(missing), sources)
    gained = sum(
        min(rule.cap, values[name] * rule.points_per_unit) for name, rule in positive.items() if name in values
    )
    lost = sum(min(rule.cap, values[name] * rule.points_per_unit) for name, rule in negative.items())
    counted = [name for name in positive if name in values]
    detail = (
        f"+{gained:.0f} from {', '.join(_pretty(n) for n in counted) or 'nothing'}; "
        f"-{lost:.0f} from {', '.join(_pretty(n) for n in negative)} (per 100 g)."
    )
    if unlisted:
        names = " and ".join(_pretty(n) for n in unlisted)
        detail += f" No {names} listed, so no points for {'it' if len(unlisted) == 1 else 'them'}."
    zeroed = item.attributes.get("nutrition_zero_because")
    if isinstance(zeroed, Mapping):
        for nutrient, reason in zeroed.items():
            if nutrient in rules:
                detail += f" {_pretty(str(nutrient)).capitalize()} counted as 0 because {reason}."
    confidence = 1.0
    reference = item.attributes.get("nutrition_reference")
    if isinstance(reference, str) and reference:
        detail += f" The package has no nutrition panel; these are {reference}."
        confidence = REFERENCE_NUTRITION_CONFIDENCE
    return Measurement(clamp(base + gained - lost), confidence, sources, (), detail)


class FoodAdapter:
    key = "food"
    uses_reviews = True

    def __init__(self, config: FoodAdapterConfig) -> None:
        self.config = config
        self.label = config.label
        self.params = config.parameters

    def score_product(self, product: AdapterProduct) -> AdapterResult:
        item = product.product
        params = self.params
        measurements = {
            "additive_risk": measure_additive_risk(item, params.additive_risk_penalty, None),
            "processing_level": measure_processing_level(item, params.nova_scores),
            "nutrient_density": measure_nutrient_density(
                item, params.nutrient_base, params.nutrient_positive, params.nutrient_negative
            ),
            "ingredient_quality": self._ingredient_quality(item),
            "allergen_clarity": self._allergen_clarity(item),
            "serving_size_honesty": self._serving_size_honesty(item),
            "real_user_score": real_user_measurement(product),
        }
        return combine(self.config.sub_scores, FoodAdapterConfig.expected_sub_scores, measurements)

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


class FoodLabelAdapter:
    """Label-only food method: additives, processing and nutrients, no reviews."""

    key = "food_label"
    uses_reviews = False

    def __init__(self, config: FoodLabelAdapterConfig) -> None:
        self.config = config
        self.label = config.label
        self.params = config.parameters

    def score_product(self, product: AdapterProduct) -> AdapterResult:
        item = product.product
        params = self.params
        measurements = {
            "additive_risk": measure_additive_risk(
                item, params.additive_risk_penalty, params.unrated_additive_risk
            ),
            "processing_level": measure_processing_level(
                item, params.nova_scores, params.nova_from_ingredients
            ),
            "nutrient_density": measure_nutrient_density(
                item, params.nutrient_base, params.nutrient_positive, params.nutrient_negative
            ),
        }
        return combine(
            self.config.sub_scores, FoodLabelAdapterConfig.expected_sub_scores, measurements
        )
