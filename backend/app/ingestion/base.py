"""The contract every data source implements."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol


@dataclass(frozen=True)
class SourceBrand:
    name: str
    service_resolution_rate: float | None
    service_response_hours: float | None
    service_sources: tuple[str, ...]


@dataclass(frozen=True)
class SourceProduct:
    barcode: str
    name: str
    brand: str
    category: str
    subcategory: str
    price_cents: int | None
    currency: str
    description: str
    attributes: Mapping[str, Any]
    field_sources: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class SourceReviewer:
    external_id: str
    account_created_at: datetime
    total_reviews: int
    brand_review_counts: Mapping[str, int]


@dataclass(frozen=True)
class SourceReview:
    external_id: str
    product_barcode: str
    reviewer_external_id: str
    rating: int
    title: str
    body: str
    posted_at: datetime
    verified_purchase: bool
    incentive_disclosed: bool
    source_name: str


class ProductSource(Protocol):
    """A provider of products, brands, reviewers and reviews.

    Records are matched on natural keys when ingested (brand name, product barcode,
    reviewer and review external ids), so re-running a source updates rows in place.
    """

    name: str

    def brands(self) -> Iterable[SourceBrand]: ...

    def products(self) -> Iterable[SourceProduct]: ...

    def reviewers(self) -> Iterable[SourceReviewer]: ...

    def reviews(self) -> Iterable[SourceReview]: ...
