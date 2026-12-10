"""Maps a product to the adapter (scoring method) that scores it."""

from __future__ import annotations

from app.scoring.adapters.base import CategoryAdapter
from app.scoring.adapters.electronics import ElectronicsAdapter
from app.scoring.adapters.food import FoodAdapter, FoodLabelAdapter
from app.scoring.adapters.generic import GenericAdapter
from app.scoring.config import AdapterKey, ScoringConfig


def build_adapter(key: AdapterKey, config: ScoringConfig) -> CategoryAdapter:
    if key == "food":
        return FoodAdapter(config.adapters.food)
    if key == "food_label":
        return FoodLabelAdapter(config.adapters.food_label)
    if key == "electronics":
        return ElectronicsAdapter(config.adapters.electronics)
    return GenericAdapter(config.adapters.generic)


def adapter_for(category: str, config: ScoringConfig, data_source: str | None = None) -> CategoryAdapter:
    """The adapter weights.yaml names for the product's data source, else for its
    category; the generic fallback for any other category."""
    return build_adapter(config.adapter_key_for(category, data_source), config)
