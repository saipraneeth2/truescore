"""Maps a product category to the adapter that scores it."""

from __future__ import annotations

from app.scoring.adapters.base import CategoryAdapter
from app.scoring.adapters.electronics import ElectronicsAdapter
from app.scoring.adapters.food import FoodAdapter
from app.scoring.adapters.generic import GenericAdapter
from app.scoring.config import AdapterKey, ScoringConfig


def build_adapter(key: AdapterKey, config: ScoringConfig) -> CategoryAdapter:
    if key == "food":
        return FoodAdapter(config.adapters.food)
    if key == "electronics":
        return ElectronicsAdapter(config.adapters.electronics)
    return GenericAdapter(config.adapters.generic)


def adapter_for(category: str, config: ScoringConfig) -> CategoryAdapter:
    """The adapter configured for ``category``; the generic fallback for any other."""
    return build_adapter(config.adapter_key_for(category), config)
