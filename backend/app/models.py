"""Database models. PostgreSQL in production (JSONB columns); the same models run on
SQLite for fast API tests (plain JSON columns)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.scoring.types import DEMO_DATA_SOURCE

JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(moment: datetime) -> datetime:
    """SQLite drops tzinfo on the way back; PostgreSQL keeps it. Normalize both."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


class Base(DeclarativeBase):
    type_annotation_map = {
        dict[str, Any]: JSONType,
        dict[str, list[str]]: JSONType,
        dict[str, int]: JSONType,
        list[str]: JSONType,
        datetime: DateTime(timezone=True),
    }


class Brand(Base):
    __tablename__ = "brands"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    service_resolution_rate: Mapped[float | None]
    service_response_hours: Mapped[float | None]
    service_sources: Mapped[list[str]] = mapped_column(default=list)

    products: Mapped[list[Product]] = relationship(back_populates="brand")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    barcode: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    brand_id: Mapped[int] = mapped_column(ForeignKey("brands.id"), index=True)
    category: Mapped[str] = mapped_column(String(64), index=True)
    subcategory: Mapped[str] = mapped_column(String(64), index=True)
    price_cents: Mapped[int | None]
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    description: Mapped[str] = mapped_column(Text, default="")
    attributes: Mapped[dict[str, Any]] = mapped_column(default=dict)
    field_sources: Mapped[dict[str, list[str]]] = mapped_column(default=dict)
    # Which ingestion source supplied the product (weights.yaml may pick a method by it).
    data_source: Mapped[str] = mapped_column(String(32), default=DEMO_DATA_SOURCE, index=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    brand: Mapped[Brand] = relationship(back_populates="products")
    reviews: Mapped[list[Review]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )
    score_records: Mapped[list[ScoreRecord]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )


class Reviewer(Base):
    __tablename__ = "reviewers"

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str] = mapped_column(String(64), unique=True)
    account_created_at: Mapped[datetime]
    total_reviews: Mapped[int]
    brand_review_counts: Mapped[dict[str, int]] = mapped_column(default=dict)

    reviews: Mapped[list[Review]] = relationship(back_populates="reviewer")


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="ck_reviews_rating_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str] = mapped_column(String(64), unique=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("reviewers.id"), index=True)
    rating: Mapped[int]
    title: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    posted_at: Mapped[datetime]
    verified_purchase: Mapped[bool]
    incentive_disclosed: Mapped[bool] = mapped_column(default=False)
    source_name: Mapped[str] = mapped_column(String(80))

    product: Mapped[Product] = relationship(back_populates="reviews")
    reviewer: Mapped[Reviewer] = relationship(back_populates="reviews")


class ScoreRecord(Base):
    """One computed score, kept so a historical score stays explainable.

    ``payload`` holds the full breakdown exactly as the API served it, including every
    sub-score, weight and source, under the methodology version and weights hash it
    was computed with. A new record is written only when the data or the weights
    change; otherwise the latest record is reused.
    """

    __tablename__ = "score_records"
    __table_args__ = (
        UniqueConstraint(
            "product_id", "config_hash", "data_fingerprint", name="uq_score_records_inputs"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    methodology_version: Mapped[str] = mapped_column(String(32))
    config_hash: Mapped[str] = mapped_column(String(16))
    data_fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24))
    true_score: Mapped[int | None]
    band: Mapped[str | None] = mapped_column(String(8))
    confidence: Mapped[float]
    payload: Mapped[dict[str, Any]]
    computed_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)

    product: Mapped[Product] = relationship(back_populates="score_records")
