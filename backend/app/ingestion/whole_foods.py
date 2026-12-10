"""Single fresh foods: produce sold as itself, with nothing added.

By law a single raw food needs no ingredient list, and many bags of potatoes, onions
or apples carry no nutrition panel either, so a label source can't say what's in them.
When a product with no ingredient list is recognisably one fresh food (its Open Food
Facts category, or its name, with no word suggesting processing), the food is its own
single ingredient: no additives, processing group 1 by the NOVA rules. When the package
has no usable nutrition panel, USDA FoodData Central's reference values for that raw
food stand in, and the score says so.

The reference table (reference/usda_fresh_produce.json) is public-domain USDA data,
generated from the FDC API by FDC ID.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

REFERENCE_PATH = Path(__file__).parent / "reference" / "usda_fresh_produce.json"
WHOLE_FOOD_KEY = "whole_food"
REFERENCE_KEY = "nutrition_reference"
SINGLE_FOOD_SOURCE = "Single fresh food (no ingredient list by law)"
USDA_SOURCE = "USDA FoodData Central"
# Nutrients a package panel must have for it to be used instead of the reference.
PANEL_NUTRIENTS = ("energy_kcal", "sugars_g", "saturated_fat_g", "sodium_mg")

_WORD = re.compile(r"[a-z]+")


@dataclass(frozen=True)
class WholeFood:
    key: str
    name: str
    fdc_id: int
    description: str
    category_tags: tuple[str, ...]
    name_words: tuple[str, ...]
    nutrition_per_100g: Mapping[str, float]


@dataclass(frozen=True)
class WholeFoodReference:
    foods: tuple[WholeFood, ...]
    processed_words: frozenset[str]


def parse_reference(data: Mapping[str, Any]) -> WholeFoodReference:
    foods = tuple(
        WholeFood(
            key=str(item["key"]),
            name=str(item["name"]),
            fdc_id=int(item["fdc_id"]),
            description=str(item["description"]),
            category_tags=tuple(str(tag) for tag in item["category_tags"]),
            name_words=tuple(str(word).lower() for word in item["name_words"]),
            nutrition_per_100g={str(k): float(v) for k, v in item["nutrition_per_100g"].items()},
        )
        for item in data["foods"]
    )
    return WholeFoodReference(foods=foods, processed_words=frozenset(str(w).lower() for w in data["processed_words"]))


@lru_cache(maxsize=1)
def load_reference(path: Path = REFERENCE_PATH) -> WholeFoodReference:
    return parse_reference(json.loads(path.read_text(encoding="utf-8")))


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _has_phrase(words: Sequence[str], phrase: str) -> bool:
    parts = phrase.split()
    return any(list(words[i : i + len(parts)]) == parts for i in range(len(words) - len(parts) + 1))


def match_whole_food(
    names: Sequence[str], category_tags: Sequence[str], reference: WholeFoodReference
) -> WholeFood | None:
    """The single fresh food these names or categories describe, or None.

    No name may contain a word that suggests processing ("powder", "chips",
    "frozen", ...). Then a category tag decides; failing that, exactly one food must
    be named: a name naming two foods ("potato and onion medley") is not one food.
    """
    word_lists = [_words(name) for name in names if name]
    if any(reference.processed_words & set(words) for words in word_lists):
        return None
    tags = set(category_tags)
    by_tag = [food for food in reference.foods if tags & set(food.category_tags)]
    if len(by_tag) == 1:
        return by_tag[0]
    named = {
        food.key: food
        for food in reference.foods
        for words in word_lists
        if any(_has_phrase(words, phrase) for phrase in food.name_words)
    }
    # "Sweet potatoes" also names "potatoes"; the longer phrase is the food meant.
    if {"sweet_potatoes", "potatoes"} <= set(named):
        named.pop("potatoes")
    return next(iter(named.values())) if len(named) == 1 else None


def apply_whole_food(
    attributes: Mapping[str, Any], field_sources: Mapping[str, tuple[str, ...]], food: WholeFood
) -> tuple[dict[str, Any], dict[str, tuple[str, ...]]]:
    """The product as its own single ingredient. Its label's nutrition panel is kept
    when it has the nutrients the score subtracts for; otherwise the USDA reference
    values for the raw food replace it (never mixed with the label's)."""
    merged = dict(attributes)
    sources = dict(field_sources)
    merged["ingredients_text"] = food.name
    merged["additives"] = []
    merged[WHOLE_FOOD_KEY] = {"key": food.key, "name": food.name, "fdc_id": food.fdc_id}
    sources["ingredients_text"] = (SINGLE_FOOD_SOURCE,)
    sources["additives"] = (SINGLE_FOOD_SOURCE,)
    nutrition = merged.get("nutrition_per_100g")
    panel_complete = isinstance(nutrition, Mapping) and all(key in nutrition for key in PANEL_NUTRIENTS)
    if not panel_complete:
        merged["nutrition_per_100g"] = dict(food.nutrition_per_100g)
        merged.pop("nutrition_zero_because", None)
        merged[REFERENCE_KEY] = f"USDA reference values for {food.description.split(' (')[0].lower()} (FDC {food.fdc_id})"
        sources["nutrition_per_100g"] = (USDA_SOURCE,)
    return merged, sources
