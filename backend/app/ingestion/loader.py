"""Upserts a ProductSource into the database."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingestion.base import ProductSource, SourceBrand, SourceProduct, SourceReview, SourceReviewer
from app.models import Brand, Product, Review, Reviewer


class IngestError(ValueError):
    """A source record refers to something the source never provided."""


@dataclass(frozen=True)
class IngestStats:
    brands: int
    products: int
    reviewers: int
    reviews: int


def ingest(session: Session, source: ProductSource) -> IngestStats:
    """Insert new records and update existing ones, matched on natural keys.

    Re-ingesting identical data issues no UPDATE, so a product's updated_at (and the
    fingerprint its stored scores are keyed on) only moves when its data does.
    Flushes but does not commit; the caller owns the transaction.
    """
    brands, brand_count = _upsert_brands(session, source.brands())
    products, product_count = _upsert_products(session, source.products(), brands)
    reviewers, reviewer_count = _upsert_reviewers(session, source.reviewers())
    review_count = _upsert_reviews(session, source.reviews(), products, reviewers)
    return IngestStats(
        brands=brand_count, products=product_count, reviewers=reviewer_count, reviews=review_count
    )


def _upsert_brands(session: Session, records: Iterable[SourceBrand]) -> tuple[dict[str, Brand], int]:
    rows = {row.name: row for row in session.scalars(select(Brand))}
    count = 0
    for record in records:
        row = rows.get(record.name)
        if row is None:
            row = Brand(name=record.name)
            session.add(row)
            rows[record.name] = row
        elif not record.has_service_record:
            count += 1
            continue
        row.service_resolution_rate = record.service_resolution_rate
        row.service_response_hours = record.service_response_hours
        row.service_sources = list(record.service_sources)
        count += 1
    session.flush()
    return rows, count


def _upsert_products(
    session: Session, records: Iterable[SourceProduct], brands: dict[str, Brand]
) -> tuple[dict[str, Product], int]:
    rows = {row.barcode: row for row in session.scalars(select(Product))}
    count = 0
    for record in records:
        brand = brands.get(record.brand)
        if brand is None:
            raise IngestError(f"product {record.barcode} names unknown brand {record.brand!r}")
        row = rows.get(record.barcode)
        if row is None:
            row = Product(barcode=record.barcode)
            session.add(row)
            rows[record.barcode] = row
        row.name = record.name
        row.brand = brand
        row.category = record.category
        row.subcategory = record.subcategory
        row.price_cents = record.price_cents
        row.currency = record.currency
        row.description = record.description
        row.attributes = dict(record.attributes)
        row.field_sources = {key: list(values) for key, values in record.field_sources.items()}
        row.data_source = record.data_source
        count += 1
    session.flush()
    return rows, count


def _upsert_reviewers(session: Session, records: Iterable[SourceReviewer]) -> tuple[dict[str, Reviewer], int]:
    rows = {row.external_id: row for row in session.scalars(select(Reviewer))}
    count = 0
    for record in records:
        row = rows.get(record.external_id)
        if row is None:
            row = Reviewer(external_id=record.external_id)
            session.add(row)
            rows[record.external_id] = row
        row.account_created_at = record.account_created_at
        row.total_reviews = record.total_reviews
        row.brand_review_counts = dict(record.brand_review_counts)
        count += 1
    session.flush()
    return rows, count


def _upsert_reviews(
    session: Session,
    records: Iterable[SourceReview],
    products: dict[str, Product],
    reviewers: dict[str, Reviewer],
) -> int:
    rows = {row.external_id: row for row in session.scalars(select(Review))}
    count = 0
    for record in records:
        product = products.get(record.product_barcode)
        reviewer = reviewers.get(record.reviewer_external_id)
        if product is None:
            raise IngestError(f"review {record.external_id} names unknown product {record.product_barcode}")
        if reviewer is None:
            raise IngestError(
                f"review {record.external_id} names unknown reviewer {record.reviewer_external_id}"
            )
        row = rows.get(record.external_id)
        if row is None:
            row = Review(external_id=record.external_id)
            session.add(row)
            rows[record.external_id] = row
        row.product = product
        row.reviewer = reviewer
        row.rating = record.rating
        row.title = record.title
        row.body = record.body
        row.posted_at = record.posted_at
        row.verified_purchase = record.verified_purchase
        row.incentive_disclosed = record.incentive_disclosed
        row.source_name = record.source_name
        count += 1
    session.flush()
    return count
