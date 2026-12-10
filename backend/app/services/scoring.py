"""Bridges stored rows and the pure scoring engine, and keeps score history.

A score is computed from the product's current data and the current weights. Each
distinct (weights hash, data fingerprint) pair is stored once as a ScoreRecord with
the full payload, so the same request reuses it and older scores stay explainable.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.barcodes import barcode_variants
from app.models import Product, Review, ScoreRecord, as_utc, utcnow
from app.scoring.config import ScoringConfig
from app.scoring.engine import compute_true_score
from app.scoring.types import (
    BrandInput,
    ProductInput,
    ReviewerProfile,
    ReviewInput,
    ScoreResult,
)


def product_query() -> Select[Product]:
    """Products with everything the engine needs loaded in a fixed number of queries."""
    return select(Product).options(
        selectinload(Product.brand),
        selectinload(Product.reviews).selectinload(Review.reviewer),
    )


def load_product(session: Session, product_id: int) -> Product | None:
    return session.scalars(product_query().where(Product.id == product_id)).first()


def load_product_by_barcode(session: Session, barcode: str) -> Product | None:
    variants = barcode_variants(barcode.strip())
    return session.scalars(product_query().where(Product.barcode.in_(variants))).first()


def build_product_input(product: Product) -> ProductInput:
    brand = product.brand
    reviews = tuple(
        ReviewInput(
            review_id=review.external_id,
            rating=review.rating,
            title=review.title,
            body=review.body,
            posted_at=as_utc(review.posted_at),
            verified_purchase=review.verified_purchase,
            incentive_disclosed=review.incentive_disclosed,
            reviewer=ReviewerProfile(
                external_id=review.reviewer.external_id,
                account_created_at=as_utc(review.reviewer.account_created_at),
                total_reviews=review.reviewer.total_reviews,
                brand_review_counts=dict(review.reviewer.brand_review_counts),
            ),
            source=review.source_name,
        )
        for review in sorted(product.reviews, key=lambda item: item.id)
    )
    return ProductInput(
        product_id=str(product.id),
        name=product.name,
        category=product.category,
        subcategory=product.subcategory,
        brand=BrandInput(
            name=brand.name,
            service_resolution_rate=brand.service_resolution_rate,
            service_response_hours=brand.service_response_hours,
            sources=tuple(brand.service_sources),
        ),
        attributes=dict(product.attributes),
        field_sources={key: tuple(values) for key, values in product.field_sources.items()},
        reviews=reviews,
        updated_at=as_utc(product.updated_at),
        data_source=product.data_source,
    )


def data_fingerprint(item: ProductInput) -> str:
    """Hash of everything the engine reads, so a stored score is reused only when the
    data is unchanged."""
    content = {
        "category": item.category,
        "data_source": item.data_source,
        "attributes": item.attributes,
        "field_sources": item.field_sources,
        "brand": [
            item.brand.name,
            item.brand.service_resolution_rate,
            item.brand.service_response_hours,
            item.brand.sources,
        ],
        "reviews": [
            [
                review.review_id,
                review.rating,
                review.title,
                review.body,
                review.posted_at.isoformat(),
                review.verified_purchase,
                review.incentive_disclosed,
                review.source,
                review.reviewer.external_id,
                review.reviewer.account_created_at.isoformat(),
                review.reviewer.total_reviews,
                dict(sorted(review.reviewer.brand_review_counts.items())),
            ]
            for review in item.reviews
        ],
    }
    encoded = json.dumps(content, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _reason_list(counts: Mapping[str, int], config: ScoringConfig) -> list[dict[str, Any]]:
    signals = config.authenticity.signals.as_mapping()
    return [
        {"code": code, "label": signals[code].label, "count": count}
        for code, count in counts.items()
        if code in signals
    ]


def _round(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)


def score_payload(result: ScoreResult, config: ScoringConfig) -> dict[str, Any]:
    """The score exactly as the API serves it (camelCase), minus the record timestamp."""
    stats = result.review_stats
    adapter_config = getattr(config.adapters, result.adapter)
    return {
        "status": result.status,
        "trueScore": result.true_score,
        "band": result.band.key if result.band else None,
        "bandLabel": result.band.label if result.band else None,
        "verdict": result.verdict,
        "confidence": round(result.confidence, 2),
        "adapter": result.adapter,
        "adapterLabel": adapter_config.label,
        "usesReviews": result.uses_reviews,
        "methodologyVersion": result.methodology_version,
        "configHash": result.config_hash,
        "dataAsOf": result.data_as_of.isoformat(),
        "missingFields": list(result.missing_fields),
        "insufficientReasons": list(result.insufficient_reasons),
        "reviewCount": stats.total,
        "excludedReviewCount": stats.excluded,
        "sources": [
            {"name": source.name, "kind": source.kind, "count": source.count}
            for source in result.sources
        ],
        "subScores": [
            {
                "key": sub.key,
                "label": sub.label,
                "description": sub.description,
                "score": sub.score,
                "weight": round(sub.weight, 4),
                "weightedContribution": _round(sub.weighted_contribution, 2),
                "confidence": round(sub.confidence, 2),
                "sources": list(sub.sources),
                "sourceCount": len(sub.sources),
                "missingFields": list(sub.missing_fields),
                "detail": sub.detail,
            }
            for sub in result.sub_scores
        ],
        "reviewStats": {
            "total": stats.total,
            "included": stats.included,
            "excluded": stats.excluded,
            "downWeighted": stats.down_weighted,
            "effectiveSampleSize": round(stats.effective_sample_size, 1),
            "realUserScore": _round(stats.real_user_score, 1),
            "unfilteredRealUserScore": _round(stats.unfiltered_real_user_score, 1),
            "exclusionThreshold": stats.exclusion_threshold,
            "minimumEffectiveReviews": stats.minimum_effective_reviews,
            "excludedByReason": _reason_list(stats.excluded_by_reason, config),
            "flaggedByReason": _reason_list(stats.flagged_by_reason, config),
        },
    }


def _find_record(session: Session, product_id: int, config_hash: str, fingerprint: str) -> ScoreRecord | None:
    return session.scalars(
        select(ScoreRecord).where(
            ScoreRecord.product_id == product_id,
            ScoreRecord.config_hash == config_hash,
            ScoreRecord.data_fingerprint == fingerprint,
        )
    ).first()


def evaluate(product: Product, config: ScoringConfig) -> ScoreResult:
    """Score a product without storing anything (used for per-review verdicts)."""
    return compute_true_score(build_product_input(product), config)


def current_score(session: Session, product: Product, config: ScoringConfig) -> ScoreRecord:
    """The stored score for the product's current data and weights, computing and
    storing it first if this combination has not been scored yet."""
    item = build_product_input(product)
    fingerprint = data_fingerprint(item)
    existing = _find_record(session, product.id, config.config_hash, fingerprint)
    if existing is not None:
        return existing

    result = compute_true_score(item, config)
    record = ScoreRecord(
        product_id=product.id,
        methodology_version=result.methodology_version,
        config_hash=result.config_hash,
        data_fingerprint=fingerprint,
        status=result.status,
        true_score=result.true_score,
        band=result.band.key if result.band else None,
        confidence=round(result.confidence, 4),
        payload=score_payload(result, config),
        computed_at=utcnow(),
    )
    try:
        with session.begin_nested():
            session.add(record)
    except IntegrityError:
        # Another request stored the same score first; use theirs.
        stored = _find_record(session, product.id, config.config_hash, fingerprint)
        if stored is None:
            raise
        return stored
    return record


def current_scores(
    session: Session, products: Sequence[Product], config: ScoringConfig
) -> dict[int, ScoreRecord]:
    return {product.id: current_score(session, product, config) for product in products}


def score_history(session: Session, product_id: int) -> list[ScoreRecord]:
    return list(
        session.scalars(
            select(ScoreRecord)
            .where(ScoreRecord.product_id == product_id)
            .order_by(ScoreRecord.computed_at.desc(), ScoreRecord.id.desc())
        )
    )
