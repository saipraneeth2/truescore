"""Score breakdown, score history, per-review verdicts, and the methodology itself."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import ConfigDep, SessionDep, require_product
from app.models import as_utc
from app.schemas import (
    AdapterOut,
    AuthenticityOut,
    BandOut,
    MethodologyResponse,
    MethodologySubScoreOut,
    ReviewOut,
    ReviewReasonOut,
    ReviewsResponse,
    ScoreBreakdown,
    ScoreHistoryEntry,
    ScoreHistoryResponse,
    SignalOut,
)
from app.ingestion.sources import data_source_label
from app.scoring.adapters.registry import build_adapter
from app.scoring.config import ADAPTER_KEYS, AdapterConfig, AdapterKey, ScoringConfig
from app.services.scoring import current_score, evaluate, score_history

router = APIRouter(tags=["scores"])

@router.get("/products/{product_id}/score", response_model=ScoreBreakdown, response_model_by_alias=True)
def get_score(product_id: int, session: SessionDep, config: ConfigDep) -> ScoreBreakdown:
    product = require_product(session, product_id)
    return ScoreBreakdown.from_record(current_score(session, product, config))


@router.get(
    "/products/{product_id}/score/history", response_model=ScoreHistoryResponse, response_model_by_alias=True
)
def get_score_history(product_id: int, session: SessionDep, config: ConfigDep) -> ScoreHistoryResponse:
    product = require_product(session, product_id)
    current_score(session, product, config)
    session.flush()
    return ScoreHistoryResponse(
        product_id=product.id,
        entries=[
            ScoreHistoryEntry(
                status="scored" if record.status == "scored" else "insufficient_data",
                true_score=record.true_score,
                band=record.payload.get("band"),
                confidence=record.confidence,
                methodology_version=record.methodology_version,
                config_hash=record.config_hash,
                computed_at=record.computed_at,
            )
            for record in score_history(session, product.id)
        ],
    )


@router.get("/products/{product_id}/reviews", response_model=ReviewsResponse, response_model_by_alias=True)
def get_reviews(
    product_id: int,
    session: SessionDep,
    config: ConfigDep,
    excluded_only: Annotated[bool, Query(alias="excludedOnly")] = False,
) -> ReviewsResponse:
    """Every review with the authenticity weight and the signals that fired."""
    product = require_product(session, product_id)
    verdicts = {verdict.review_id: verdict for verdict in evaluate(product, config).review_verdicts}
    labels = {code: signal.label for code, signal in config.authenticity.signals.as_mapping().items()}
    items = []
    for review in sorted(product.reviews, key=lambda item: as_utc(item.posted_at), reverse=True):
        verdict = verdicts[review.external_id]
        if excluded_only and not verdict.excluded:
            continue
        items.append(
            ReviewOut(
                id=review.external_id,
                rating=review.rating,
                title=review.title,
                body=review.body,
                posted_at=as_utc(review.posted_at),
                source=review.source_name,
                verified_purchase=review.verified_purchase,
                authenticity_weight=round(verdict.weight, 3),
                excluded=verdict.excluded,
                reasons=[ReviewReasonOut(code=code, label=labels.get(code, code)) for code in verdict.reasons],
            )
        )
    return ReviewsResponse(
        product_id=product.id, exclusion_threshold=config.authenticity.exclusion_threshold, items=items
    )


def _adapter_out(key: AdapterKey, adapter: AdapterConfig, config: ScoringConfig) -> AdapterOut:
    total = sum(sub.weight for sub in adapter.sub_scores.values())
    return AdapterOut(
        key=key,
        label=adapter.label,
        categories=sorted(category for category, target in config.category_adapters.items() if target == key),
        data_sources=sorted(
            data_source_label(source) for source, target in config.source_adapters.items() if target == key
        ),
        uses_reviews=build_adapter(key, config).uses_reviews,
        is_fallback=key == "generic",
        sub_scores=[
            MethodologySubScoreOut(
                key=name,
                label=sub.label,
                description=sub.description,
                weight=round(sub.weight / total, 4),
                raw_weight=sub.weight,
            )
            for name, sub in adapter.sub_scores.items()
        ],
    )


@router.get("/methodology", response_model=MethodologyResponse, response_model_by_alias=True)
def get_methodology(config: ConfigDep) -> MethodologyResponse:
    """The live weights.yaml, so the app can show exactly how scores are made."""
    signals = config.authenticity.signals.as_mapping()
    return MethodologyResponse(
        methodology_version=config.methodology_version,
        config_hash=config.config_hash,
        bands=[BandOut(key=band.key, label=band.label, min=band.min, max=band.max) for band in config.bands],
        authenticity=AuthenticityOut(
            exclusion_threshold=config.authenticity.exclusion_threshold,
            min_effective_reviews=config.authenticity.min_effective_reviews,
            confidence_k=config.authenticity.confidence_k,
            signals=[
                SignalOut(
                    code=code,
                    label=signal.label,
                    description=signal.description,
                    multiplier=signal.multiplier,
                    parameters=signal.model_dump(exclude={"label", "description", "multiplier"}),
                )
                for code, signal in signals.items()
            ],
        ),
        adapters=[_adapter_out(key, config.adapters.get(key), config) for key in ADAPTER_KEYS],
    )
