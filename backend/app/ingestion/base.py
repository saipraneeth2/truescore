"""The contract every data source implements."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from app.scoring.types import DEMO_DATA_SOURCE


@dataclass(frozen=True)
class SourceBrand:
    name: str
    service_resolution_rate: float | None
    service_response_hours: float | None
    service_sources: tuple[str, ...]
    # False when the source knows nothing about the brand's customer service: a brand
    # that already exists keeps its service record instead of having it blanked.
    has_service_record: bool = True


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
    data_source: str = DEMO_DATA_SOURCE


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


class SingleProductSource:
    """A ProductSource holding one product (and no reviews), for sources asked about
    one barcode at a time. The product's brand is passed without a service record, so
    an existing brand keeps its own."""

    def __init__(self, product: SourceProduct, name: str) -> None:
        self.product = product
        self.name = name

    def brands(self) -> Iterable[SourceBrand]:
        return [
            SourceBrand(
                name=self.product.brand,
                service_resolution_rate=None,
                service_response_hours=None,
                service_sources=(),
                has_service_record=False,
            )
        ]

    def products(self) -> Iterable[SourceProduct]:
        return [self.product]

    def reviewers(self) -> Iterable[SourceReviewer]:
        return []

    def reviews(self) -> Iterable[SourceReview]:
        return []


class LookupUnavailable(RuntimeError):
    """An on-demand source could not be reached or answered with an error."""


class ProductLookup(Protocol):
    """An on-demand source asked for one barcode at a time (a scan of a product that
    is not in the database yet)."""

    def find(self, barcode: str) -> ProductSource | None:
        """A source holding that one product, or None when the source does not have it.

        Raises LookupUnavailable when the source cannot answer right now.
        """
        ...
