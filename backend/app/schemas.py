"""API response schemas. Field names are snake_case in Python and camelCase on the wire.

Every score payload (ScoreSummary and everything built on it) carries sources,
excludedReviewCount, confidence and methodologyVersion.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.models import Product, ScoreRecord


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class SourceCountOut(CamelModel):
    name: str
    kind: Literal["data", "reviews"]
    count: int


class ReasonCountOut(CamelModel):
    code: str
    label: str
    count: int


class SubScoreOut(CamelModel):
    key: str
    label: str
    description: str
    score: float | None
    weight: float
    weighted_contribution: float | None
    confidence: float
    sources: list[str]
    source_count: int
    missing_fields: list[str]
    detail: str


class ReviewStatsOut(CamelModel):
    total: int
    included: int
    excluded: int
    down_weighted: int
    effective_sample_size: float
    real_user_score: float | None
    unfiltered_real_user_score: float | None
    exclusion_threshold: float
    minimum_effective_reviews: float
    excluded_by_reason: list[ReasonCountOut]
    flagged_by_reason: list[ReasonCountOut]


class ScoreSummary(CamelModel):
    status: Literal["scored", "insufficient_data"]
    true_score: int | None
    band: Literal["red", "amber", "green"] | None
    band_label: str | None
    verdict: str
    confidence: float
    methodology_version: str
    config_hash: str
    review_count: int
    excluded_review_count: int
    sources: list[SourceCountOut]
    missing_fields: list[str]
    insufficient_reasons: list[str]
    last_updated: datetime
    data_as_of: datetime

    @classmethod
    def from_record(cls, record: ScoreRecord) -> ScoreSummary:
        return cls.model_validate({**record.payload, "lastUpdated": record.computed_at})


class ScoreBreakdown(ScoreSummary):
    product_id: int
    adapter: str
    adapter_label: str
    sub_scores: list[SubScoreOut]
    review_stats: ReviewStatsOut

    @classmethod
    def from_record(cls, record: ScoreRecord) -> ScoreBreakdown:
        return cls.model_validate(
            {**record.payload, "lastUpdated": record.computed_at, "productId": record.product_id}
        )


class ProductOut(CamelModel):
    id: int
    barcode: str
    name: str
    brand: str
    category: str
    subcategory: str
    price: float | None
    currency: str
    description: str
    attributes: dict[str, Any]

    @classmethod
    def from_model(cls, product: Product) -> ProductOut:
        return cls(
            id=product.id,
            barcode=product.barcode,
            name=product.name,
            brand=product.brand.name,
            category=product.category,
            subcategory=product.subcategory,
            price=None if product.price_cents is None else product.price_cents / 100,
            currency=product.currency,
            description=product.description,
            attributes=dict(product.attributes),
        )


class ProductWithScore(ProductOut):
    score: ScoreSummary

    @classmethod
    def build(cls, product: Product, record: ScoreRecord) -> ProductWithScore:
        return cls(**ProductOut.from_model(product).model_dump(), score=ScoreSummary.from_record(record))


class ProductSearchResponse(CamelModel):
    query: str | None
    items: list[ProductWithScore]


class AlternativeOut(CamelModel):
    product: ProductOut
    score: ScoreSummary
    score_delta: int | None
    reason: str
    reason_key: str | None


class AlternativesResponse(CamelModel):
    product_id: int
    category: str
    subcategory: str
    current_score: int | None
    alternatives: list[AlternativeOut]


class ScoreHistoryEntry(CamelModel):
    status: Literal["scored", "insufficient_data"]
    true_score: int | None
    band: Literal["red", "amber", "green"] | None
    confidence: float
    methodology_version: str
    config_hash: str
    computed_at: datetime


class ScoreHistoryResponse(CamelModel):
    product_id: int
    entries: list[ScoreHistoryEntry]


class ReviewReasonOut(CamelModel):
    code: str
    label: str


class ReviewOut(CamelModel):
    id: str
    rating: int
    title: str
    body: str
    posted_at: datetime
    source: str
    verified_purchase: bool
    authenticity_weight: float
    excluded: bool
    reasons: list[ReviewReasonOut]


class ReviewsResponse(CamelModel):
    product_id: int
    exclusion_threshold: float
    items: list[ReviewOut]


class BandOut(CamelModel):
    key: Literal["red", "amber", "green"]
    label: str
    min: int
    max: int


class SignalOut(CamelModel):
    code: str
    label: str
    description: str
    multiplier: float
    parameters: dict[str, Any]


class AuthenticityOut(CamelModel):
    exclusion_threshold: float
    min_effective_reviews: float
    confidence_k: float
    signals: list[SignalOut]


class MethodologySubScoreOut(CamelModel):
    key: str
    label: str
    description: str
    weight: float
    raw_weight: float


class AdapterOut(CamelModel):
    key: str
    label: str
    categories: list[str]
    is_fallback: bool
    sub_scores: list[MethodologySubScoreOut]


class MethodologyResponse(CamelModel):
    methodology_version: str
    config_hash: str
    bands: list[BandOut]
    authenticity: AuthenticityOut
    adapters: list[AdapterOut]


class HealthResponse(CamelModel):
    status: Literal["ok"]
    methodology_version: str
    products: int
