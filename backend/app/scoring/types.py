"""Plain data types the scoring engine reads and returns.

Everything here is an immutable value. The engine never touches a database, a file
or the network: the service layer builds these inputs from stored rows and turns the
outputs back into rows and API payloads.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Mapping

ScoreStatus = Literal["scored", "insufficient_data"]
BandKey = Literal["red", "amber", "green"]
SourceKind = Literal["data", "reviews"]


@dataclass(frozen=True)
class ReviewerProfile:
    external_id: str
    account_created_at: datetime
    total_reviews: int
    brand_review_counts: Mapping[str, int]


@dataclass(frozen=True)
class ReviewInput:
    review_id: str
    rating: int
    title: str
    body: str
    posted_at: datetime
    verified_purchase: bool
    incentive_disclosed: bool
    reviewer: ReviewerProfile
    source: str

    @property
    def text(self) -> str:
        return f"{self.title} {self.body}".strip()


@dataclass(frozen=True)
class BrandInput:
    name: str
    service_resolution_rate: float | None
    service_response_hours: float | None
    sources: tuple[str, ...]


# Data source of the bundled synthetic catalogue; real sources name themselves.
DEMO_DATA_SOURCE = "demo"


@dataclass(frozen=True)
class ProductInput:
    product_id: str
    name: str
    category: str
    subcategory: str
    brand: BrandInput
    attributes: Mapping[str, Any]
    field_sources: Mapping[str, tuple[str, ...]]
    reviews: tuple[ReviewInput, ...]
    updated_at: datetime
    # Where the product's data came from; weights.yaml can pick a method per source.
    data_source: str = DEMO_DATA_SOURCE


@dataclass(frozen=True)
class ReviewVerdict:
    """What the authenticity filter decided about one review."""

    review_id: str
    weight: float
    excluded: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class WeightedReview:
    review: ReviewInput
    verdict: ReviewVerdict


@dataclass(frozen=True)
class RealUserScore:
    """Authenticity-weighted mean rating, normalized to 0-100.

    ``score`` is None when no review survives the filter. ``sufficient`` is False when
    the effective sample size is below the configured minimum; adapters then treat
    the review-based sub-score as missing rather than guessing.
    """

    score: float | None
    unfiltered_score: float | None
    effective_sample_size: float
    confidence: float
    sufficient: bool
    minimum_effective_reviews: float


@dataclass(frozen=True)
class AuthenticityReport:
    reviews: tuple[WeightedReview, ...]
    total_count: int
    included_count: int
    excluded_count: int
    down_weighted_count: int
    excluded_by_reason: Mapping[str, int]
    flagged_by_reason: Mapping[str, int]
    exclusion_threshold: float
    real_user_score: RealUserScore
    review_sources: Mapping[str, int]

    @property
    def included(self) -> tuple[WeightedReview, ...]:
        return tuple(item for item in self.reviews if not item.verdict.excluded)

    def verdict_for(self, review_id: str) -> ReviewVerdict:
        for item in self.reviews:
            if item.verdict.review_id == review_id:
                return item.verdict
        raise KeyError(review_id)


@dataclass(frozen=True)
class AdapterProduct:
    """What a category adapter scores: the product plus its filtered reviews."""

    product: ProductInput
    reviews: AuthenticityReport


@dataclass(frozen=True)
class SubScore:
    key: str
    label: str
    description: str
    score: float | None
    weight: float
    confidence: float
    sources: tuple[str, ...]
    missing_fields: tuple[str, ...]
    detail: str

    @property
    def weighted_contribution(self) -> float | None:
        if self.score is None:
            return None
        return self.score * self.weight


@dataclass(frozen=True)
class AdapterResult:
    sub_scores: tuple[SubScore, ...]
    weights: Mapping[str, float]
    total: float | None
    confidence: float
    missing_fields: tuple[str, ...]


@dataclass(frozen=True)
class Band:
    key: BandKey
    label: str


@dataclass(frozen=True)
class SourceCount:
    name: str
    kind: SourceKind
    count: int


@dataclass(frozen=True)
class ReviewStats:
    total: int
    included: int
    excluded: int
    down_weighted: int
    effective_sample_size: float
    real_user_score: float | None
    unfiltered_real_user_score: float | None
    exclusion_threshold: float
    minimum_effective_reviews: float
    excluded_by_reason: Mapping[str, int]
    flagged_by_reason: Mapping[str, int]


@dataclass(frozen=True)
class ScoreResult:
    product_id: str
    status: ScoreStatus
    true_score: int | None
    band: Band | None
    verdict: str
    confidence: float
    adapter: str
    uses_reviews: bool
    sub_scores: tuple[SubScore, ...]
    missing_fields: tuple[str, ...]
    insufficient_reasons: tuple[str, ...]
    review_stats: ReviewStats
    sources: tuple[SourceCount, ...]
    methodology_version: str
    config_hash: str
    data_as_of: datetime
    review_verdicts: tuple[ReviewVerdict, ...] = field(default=())
