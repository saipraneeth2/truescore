"""Fallback adapter for every category without a dedicated one: the Real User Score
plus durability and value for money (both mined from authenticity-weighted reviews)
and the brand's service record."""

from __future__ import annotations

from app.scoring.adapters.base import (
    REVIEWS_FIELD,
    Measurement,
    combine,
    real_user_measurement,
    review_failure_measurement,
    review_sources,
    sentiment_mentions,
)
from app.scoring.config import GenericAdapterConfig
from app.scoring.text import PhraseMatcher
from app.scoring.types import AdapterProduct, AdapterResult, BrandInput


class GenericAdapter:
    key = "generic"
    uses_reviews = True

    def __init__(self, config: GenericAdapterConfig) -> None:
        self.config = config
        self.label = config.label
        self.params = config.parameters
        self._durability = PhraseMatcher(self.params.durability_negative_phrases)
        self._value_positive = PhraseMatcher(self.params.value_positive_phrases)
        self._value_negative = PhraseMatcher(self.params.value_negative_phrases)

    def score_product(self, product: AdapterProduct) -> AdapterResult:
        measurements = {
            "real_user_score": real_user_measurement(product),
            "durability": review_failure_measurement(
                product,
                self._durability,
                self.params.durability_share_ceiling,
                "breakage, leaks or early wear",
            ),
            "value_for_money": self._value_for_money(product),
            "brand_service": self._brand_service(product.product.brand),
        }
        return combine(self.config.sub_scores, GenericAdapterConfig.expected_sub_scores, measurements)

    def _value_for_money(self, product: AdapterProduct) -> Measurement:
        sources = review_sources(product)
        rus = product.reviews.real_user_score
        if not rus.sufficient:
            return Measurement.missing(
                [REVIEWS_FIELD],
                (
                    f"Too few authentic reviews to judge value "
                    f"({rus.effective_sample_size:.1f} effective, {rus.minimum_effective_reviews:g} needed)."
                ),
                sources,
            )
        mentions = sentiment_mentions(product.reviews.reviews, self._value_positive, self._value_negative)
        weighted = mentions.positive_weight + mentions.negative_weight
        minimum = self.params.value_min_weighted_mentions
        if weighted < minimum:
            return Measurement.missing(
                [f"{REVIEWS_FIELD}.value_mentions"],
                (
                    f"Only {weighted:.1f} weighted price-for-quality mentions in reviews; "
                    f"at least {minimum:g} are needed."
                ),
                sources,
            )
        score = 100.0 * mentions.positive_weight / weighted
        detail = (
            f"{mentions.positive_count} reviews call it good value, "
            f"{mentions.negative_count} call it overpriced (weighted {score:.0f}% positive)."
        )
        return Measurement(score, rus.confidence, sources, (), detail)

    def _brand_service(self, brand: BrandInput) -> Measurement:
        missing = [
            name
            for name, value in (
                ("brand.service_resolution_rate", brand.service_resolution_rate),
                ("brand.service_response_hours", brand.service_response_hours),
            )
            if value is None
        ]
        rate = brand.service_resolution_rate
        hours = brand.service_response_hours
        if missing or rate is None or hours is None:
            return Measurement.missing(missing, f"No service record for {brand.name}.", brand.sources)
        params = self.params
        earned = params.service_resolution_points * max(0.0, min(1.0, rate)) + (
            params.service_response_points
            * max(0.0, 1.0 - hours / params.service_response_ceiling_hours)
        )
        possible = params.service_resolution_points + params.service_response_points
        score = 100.0 * earned / possible if possible > 0 else 0.0
        detail = f"{brand.name} resolves {rate:.0%} of claims; typical reply in {hours:g} hours."
        return Measurement(score, 1.0, brand.sources, (), detail)
