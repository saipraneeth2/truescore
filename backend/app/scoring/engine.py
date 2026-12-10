"""TrueScore engine: authenticity filter -> category adapter -> band and verdict.

compute_true_score() is a pure function of a ProductInput and a ScoringConfig. When a
required sub-score has no data, the result has status "insufficient_data", a None
score, the missing fields and the reasons. It never estimates a number.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from app.scoring.adapters.base import REVIEWS_FIELD
from app.scoring.adapters.registry import adapter_for
from app.scoring.authenticity import assess_reviews
from app.scoring.config import BandConfig, ScoringConfig, VerdictConfig
from app.scoring.types import (
    AdapterProduct,
    AuthenticityReport,
    Band,
    ProductInput,
    ReviewStats,
    ScoreResult,
    SourceCount,
    SubScore,
)

def band_for(score: int, bands: Sequence[BandConfig]) -> Band:
    for band in bands:
        if band.min <= score <= band.max:
            return Band(key=band.key, label=band.label)
    raise ValueError(f"score {score} falls outside every configured band")


def _lower_first(label: str) -> str:
    return label[:1].lower() + label[1:]


def build_verdict(
    band: Band | None,
    sub_scores: Sequence[SubScore],
    report: AuthenticityReport,
    missing_fields: Sequence[str],
    rules: VerdictConfig,
) -> str:
    """One-line verdict built only from the computed sub-scores."""
    if band is None:
        data_fields = [name for name in missing_fields if not name.startswith(REVIEWS_FIELD)]
        if data_fields:
            shown = ", ".join(data_fields[:3])
            more = f" and {len(data_fields) - 3} more" if len(data_fields) > 3 else ""
            return f"Insufficient data: missing {shown}{more}."
        rus = report.real_user_score
        if REVIEWS_FIELD in missing_fields:
            return (
                f"Insufficient data: only {rus.effective_sample_size:.1f} effective authentic "
                f"reviews after excluding {report.excluded_count} suspicious ones."
            )
        return "Insufficient data: not enough price-for-quality mentions in authentic reviews."

    scored = [item for item in sub_scores if item.weight > 0 and item.score is not None]
    best = max(scored, key=lambda item: (item.score or 0.0, item.weight, item.key))
    worst = min(scored, key=lambda item: (item.score or 0.0, -item.weight, item.key))
    best_label = _lower_first(best.label)
    worst_label = _lower_first(worst.label)
    if band.key == "green":
        line = f"Strong pick: best on {best_label}"
        if worst.score is not None and worst.score < rules.weak_sub_score_below and worst.key != best.key:
            line += f", weakest on {worst_label}"
    elif band.key == "amber":
        line = f"Mixed: solid {best_label}, held back by {worst_label}"
    else:
        line = f"Hard to recommend: weak {worst_label}"
        if best.score is not None and best.score >= rules.decent_sub_score_from and best.key != worst.key:
            line += f" despite decent {best_label}"
    line += "."
    if report.total_count and report.excluded_count / report.total_count >= rules.mention_excluded_share:
        line += f" {report.excluded_count} suspicious reviews removed."
    return line


def aggregate_sources(sub_scores: Sequence[SubScore], report: AuthenticityReport) -> tuple[SourceCount, ...]:
    """Every source counted: data sources with how many sub-scores they feed, review
    sources with how many of their reviews survived the filter."""
    review_names = set(report.review_sources)
    data_counts: Counter[str] = Counter()
    for item in sub_scores:
        if item.weight <= 0:
            continue
        for source in item.sources:
            if source not in review_names:
                data_counts[source] += 1
    data = [
        SourceCount(name=name, kind="data", count=count)
        for name, count in sorted(data_counts.items(), key=lambda pair: (-pair[1], pair[0]))
    ]
    reviews = [
        SourceCount(name=name, kind="reviews", count=count)
        for name, count in sorted(report.review_sources.items(), key=lambda pair: (-pair[1], pair[0]))
    ]
    return tuple(data + reviews)


def compute_true_score(product: ProductInput, config: ScoringConfig) -> ScoreResult:
    report = assess_reviews(product.reviews, product.brand.name, config.authenticity)
    adapter = adapter_for(product.category, config, product.data_source)
    result = adapter.score_product(AdapterProduct(product=product, reviews=report))

    if result.total is None:
        true_score = None
        band = None
        reasons = tuple(
            dict.fromkeys(
                item.detail for item in result.sub_scores if item.weight > 0 and item.score is None
            )
        )
    else:
        true_score = int(round(result.total))
        band = band_for(true_score, config.bands)
        reasons = ()

    rus = report.real_user_score
    latest_review = max((review.posted_at for review in product.reviews), default=product.updated_at)
    return ScoreResult(
        product_id=product.product_id,
        status="scored" if true_score is not None else "insufficient_data",
        true_score=true_score,
        band=band,
        verdict=build_verdict(band, result.sub_scores, report, result.missing_fields, config.verdict),
        confidence=result.confidence,
        adapter=adapter.key,
        uses_reviews=adapter.uses_reviews,
        sub_scores=result.sub_scores,
        missing_fields=result.missing_fields,
        insufficient_reasons=reasons,
        review_stats=ReviewStats(
            total=report.total_count,
            included=report.included_count,
            excluded=report.excluded_count,
            down_weighted=report.down_weighted_count,
            effective_sample_size=rus.effective_sample_size,
            real_user_score=rus.score,
            unfiltered_real_user_score=rus.unfiltered_score,
            exclusion_threshold=report.exclusion_threshold,
            minimum_effective_reviews=rus.minimum_effective_reviews,
            excluded_by_reason=report.excluded_by_reason,
            flagged_by_reason=report.flagged_by_reason,
        ),
        sources=aggregate_sources(result.sub_scores, report),
        methodology_version=config.methodology_version,
        config_hash=config.config_hash,
        data_as_of=max(product.updated_at, latest_review),
        review_verdicts=tuple(item.verdict for item in report.reviews),
    )
