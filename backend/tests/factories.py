"""Builders for pure scoring-engine inputs used across the unit tests."""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any

from app.scoring.types import BrandInput, ProductInput, ReviewerProfile, ReviewInput

BASE_TIME = datetime(2026, 1, 1, tzinfo=timezone.utc)
BRAND = "Testbrand"

_VOCABULARY = (
    "battery screen sturdy hinge kitchen weekend commute pocket morning breakfast texture "
    "flavour colour packaging delivery instructions setup charger cable button volume "
    "comfort weight travel office garden winter summer gift daughter partner neighbour "
    "camera speaker microphone keyboard trackpad display brightness crunchy creamy salty "
    "sweet bitter fresh label recipe portion lunchbox picnic shower bathroom sink mirror "
    "bottle pump scent lather foam rinse skin scalp travelbag drawer shelf counter"
).split()


def distinct_text(seed: int, words: int = 16) -> str:
    """Deterministic text that does not resemble any other seed's text."""
    rng = random.Random(seed * 7919 + 17)
    return " ".join(rng.choice(_VOCABULARY) for _ in range(words)).capitalize() + "."


def reviewer(
    external_id: str,
    *,
    account_age_days: float = 900,
    total_reviews: int = 40,
    brand_reviews: int = 1,
    brand: str = BRAND,
    posted_at: datetime = BASE_TIME,
) -> ReviewerProfile:
    return ReviewerProfile(
        external_id=external_id,
        account_created_at=posted_at - timedelta(days=account_age_days),
        total_reviews=total_reviews,
        brand_review_counts={brand: brand_reviews} if brand_reviews else {},
    )


def review(
    review_id: str,
    rating: int,
    *,
    posted_at: datetime = BASE_TIME,
    text: str | None = None,
    title: str = "",
    verified: bool = True,
    incentive_disclosed: bool = False,
    account_age_days: float = 900,
    total_reviews: int = 40,
    brand_reviews: int = 1,
    source: str = "Test marketplace",
) -> ReviewInput:
    seed = sum(ord(char) * (index + 1) for index, char in enumerate(review_id))
    return ReviewInput(
        review_id=review_id,
        rating=rating,
        title=title,
        body=text if text is not None else distinct_text(seed),
        posted_at=posted_at,
        verified_purchase=verified,
        incentive_disclosed=incentive_disclosed,
        reviewer=reviewer(
            f"reviewer-{review_id}",
            account_age_days=account_age_days,
            total_reviews=total_reviews,
            brand_reviews=brand_reviews,
            posted_at=posted_at,
        ),
        source=source,
    )


def genuine_reviews(
    ratings: Sequence[int], *, prefix: str = "g", days: float = 360, texts: Sequence[str] | None = None
) -> list[ReviewInput]:
    """Trustworthy reviews spread evenly across ``days``."""
    step = days / max(1, len(ratings))
    return [
        review(
            f"{prefix}{index}",
            rating,
            posted_at=BASE_TIME + timedelta(days=step * index),
            text=None if texts is None else texts[index],
        )
        for index, rating in enumerate(ratings)
    ]


def template_cluster(count: int, *, rating: int = 5, prefix: str = "t", start_day: float = 100) -> list[ReviewInput]:
    """Near-identical templated reviews from verified, established accounts, spread out
    in time so only the text gives them away."""
    swaps = ["amazing", "awesome", "fantastic", "incredible", "wonderful", "excellent", "superb", "brilliant"]
    return [
        review(
            f"{prefix}{index}",
            rating,
            posted_at=BASE_TIME + timedelta(days=start_day + 9 * index),
            text=(
                f"This product is {swaps[index % len(swaps)]}! Best purchase I have made all year, "
                "works perfectly and arrived quickly. Highly recommend it to everyone, five stars."
            ),
        )
        for index in range(count)
    ]


def brand_input(
    *, name: str = BRAND, resolution: float | None = 0.9, response_hours: float | None = 24
) -> BrandInput:
    return BrandInput(
        name=name,
        service_resolution_rate=resolution,
        service_response_hours=response_hours,
        sources=("Brand service registry",),
    )


def product(
    category: str,
    attributes: Mapping[str, Any],
    reviews: Iterable[ReviewInput],
    *,
    brand: BrandInput | None = None,
    field_sources: Mapping[str, tuple[str, ...]] | None = None,
) -> ProductInput:
    attrs = dict(attributes)
    return ProductInput(
        product_id="p1",
        name="Test product",
        category=category,
        subcategory="test",
        brand=brand or brand_input(),
        attributes=attrs,
        field_sources=field_sources
        if field_sources is not None
        else {key: ("Manufacturer label",) for key in attrs},
        reviews=tuple(reviews),
        updated_at=BASE_TIME,
    )


def without(attributes: Mapping[str, Any], *keys: str) -> dict[str, Any]:
    return {key: value for key, value in attributes.items() if key not in keys}


def food_attributes() -> dict[str, Any]:
    return {
        "additives": [
            {"code": "E330", "name": "Citric acid", "risk": "low"},
            {"code": "E250", "name": "Sodium nitrite", "risk": "high"},
        ],
        "nova_group": 3,
        "nutrition_per_100g": {
            "energy_kcal": 300,
            "protein_g": 10,
            "fiber_g": 2,
            "sugars_g": 10,
            "saturated_fat_g": 2,
            "sodium_mg": 200,
        },
        "ingredients": [
            {"name": "Whole oats", "whole_food": True, "origin": "Canada", "organic": True},
            {"name": "Sugar", "whole_food": False, "origin": None, "organic": False},
            {"name": "Salt", "whole_food": False, "origin": None, "organic": False},
        ],
        "allergen_statement": "complete",
        "allergens": ["oats"],
        "serving_size_g": 30,
        "reference_serving_g": 30,
        "net_weight_g": 300,
        "servings_per_container": 10,
    }


def electronics_attributes() -> dict[str, Any]:
    return {
        "components": {"chipset": "flagship", "panel": "upper_mid", "battery_cell": "mid", "storage": "flagship"},
        "benchmarks": [
            {"source": "Lab One", "metric": "CPU", "percentile": 90},
            {"source": "Lab Two", "metric": "Display", "percentile": 70},
        ],
        "build_materials": {"frame": "aluminum", "back": "glass"},
        "repairability_index": 6,
        "warranty_months": 24,
        "software_update_years": 5,
        "support_channels": ["chat", "phone"],
    }


def with_rating(item: ReviewInput, rating: int) -> ReviewInput:
    return replace(item, rating=rating)
