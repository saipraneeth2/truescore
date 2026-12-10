"""The interface every category adapter implements, plus the helpers they share.

An adapter measures each of its sub-scores, then combine() turns the measurements
into an AdapterResult using the weights from weights.yaml. A sub-score with weight
above 0 whose data is missing makes the total None: the engine reports
"Insufficient data" with the missing fields instead of estimating.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from app.scoring.config import SubScoreConfig
from app.scoring.text import PhraseMatcher
from app.scoring.types import AdapterProduct, AdapterResult, ProductInput, SubScore, WeightedReview

REVIEWS_FIELD = "reviews"


class CategoryAdapter(Protocol):
    key: str
    label: str
    # False for a method that never reads reviews (label-only food).
    uses_reviews: bool

    def score_product(self, product: AdapterProduct) -> AdapterResult:
        """Return sub-scores, weights, total, confidence and missing fields."""
        ...


@dataclass(frozen=True)
class Measurement:
    score: float | None
    confidence: float
    sources: tuple[str, ...]
    missing_fields: tuple[str, ...]
    detail: str

    @classmethod
    def missing(cls, fields: Sequence[str], detail: str, sources: Sequence[str] = ()) -> Measurement:
        return cls(
            score=None,
            confidence=0.0,
            sources=tuple(sources),
            missing_fields=tuple(fields),
            detail=detail,
        )


def clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def unique(values: Iterable[str]) -> tuple[str, ...]:
    seen: dict[str, None] = {}
    for value in values:
        if value:
            seen.setdefault(value, None)
    return tuple(seen)


def field_sources(product: ProductInput, *fields: str) -> tuple[str, ...]:
    return unique(source for name in fields for source in product.field_sources.get(name, ()))


def review_sources(product: AdapterProduct) -> tuple[str, ...]:
    return tuple(product.reviews.review_sources)


def describe_missing(fields: Sequence[str]) -> str:
    return "Missing " + ", ".join(fields) + "."


def real_user_measurement(product: AdapterProduct) -> Measurement:
    report = product.reviews
    rus = report.real_user_score
    sources = review_sources(product)
    if rus.score is None or not rus.sufficient:
        return Measurement.missing(
            [REVIEWS_FIELD],
            (
                f"Only {rus.effective_sample_size:.1f} effective authentic reviews after "
                f"excluding {report.excluded_count} of {report.total_count}; "
                f"at least {rus.minimum_effective_reviews:g} are needed."
            ),
            sources,
        )
    return Measurement(
        score=rus.score,
        confidence=rus.confidence,
        sources=sources,
        missing_fields=(),
        detail=(
            f"{report.included_count} of {report.total_count} reviews counted "
            f"({report.excluded_count} excluded as inauthentic), "
            f"effective sample size {rus.effective_sample_size:.1f}."
        ),
    )


@dataclass(frozen=True)
class MentionStats:
    weighted_mentions: float
    weighted_total: float
    mention_count: int
    review_count: int

    @property
    def share(self) -> float:
        return self.weighted_mentions / self.weighted_total if self.weighted_total > 0 else 0.0


def mention_stats(reviews: Sequence[WeightedReview], matcher: PhraseMatcher) -> MentionStats:
    """Authenticity-weighted share of counted reviews that mention any phrase."""
    counted = [item for item in reviews if not item.verdict.excluded]
    mentioning = [item for item in counted if matcher.matches(item.review.text)]
    return MentionStats(
        weighted_mentions=sum(item.verdict.weight for item in mentioning),
        weighted_total=sum(item.verdict.weight for item in counted),
        mention_count=len(mentioning),
        review_count=len(counted),
    )


@dataclass(frozen=True)
class SentimentMentions:
    positive_weight: float
    negative_weight: float
    positive_count: int
    negative_count: int


def sentiment_mentions(
    reviews: Sequence[WeightedReview], positive: PhraseMatcher, negative: PhraseMatcher
) -> SentimentMentions:
    """Weighted positive and negative mentions. Negative phrases are matched first and
    removed, so "not worth it" never also counts as "worth it"."""
    positive_weight = negative_weight = 0.0
    positive_count = negative_count = 0
    for item in reviews:
        if item.verdict.excluded:
            continue
        text = item.review.text
        if negative.matches(text):
            negative_weight += item.verdict.weight
            negative_count += 1
        if positive.matches(negative.strip(text)):
            positive_weight += item.verdict.weight
            positive_count += 1
    return SentimentMentions(positive_weight, negative_weight, positive_count, negative_count)


def review_failure_measurement(
    product: AdapterProduct,
    matcher: PhraseMatcher,
    ceiling: float,
    what: str,
) -> Measurement:
    """Score from the weighted share of reviews reporting a problem: 0 % -> 100,
    ``ceiling`` or more -> 0. Needs enough authentic reviews to mean anything."""
    rus = product.reviews.real_user_score
    sources = review_sources(product)
    if not rus.sufficient:
        return Measurement.missing(
            [REVIEWS_FIELD],
            (
                f"Too few authentic reviews to measure {what} "
                f"({rus.effective_sample_size:.1f} effective, {rus.minimum_effective_reviews:g} needed)."
            ),
            sources,
        )
    stats = mention_stats(product.reviews.reviews, matcher)
    score = 100.0 * (1.0 - min(1.0, stats.share / ceiling))
    return Measurement(
        score=score,
        confidence=rus.confidence,
        sources=sources,
        missing_fields=(),
        detail=(
            f"{stats.mention_count} of {stats.review_count} counted reviews report {what} "
            f"({stats.share:.0%} by authenticity weight)."
        ),
    )


def combine(
    configs: Mapping[str, SubScoreConfig],
    order: Sequence[str],
    measurements: Mapping[str, Measurement],
) -> AdapterResult:
    """Weighted mean of the measured sub-scores, or None when a weighted one is missing."""
    raw_total = sum(configs[key].weight for key in order)
    weights = {key: configs[key].weight / raw_total for key in order}

    sub_scores: list[SubScore] = []
    missing: list[str] = []
    total = 0.0
    confidence = 0.0
    complete = True
    for key in order:
        config = configs[key]
        measurement = measurements[key]
        weight = weights[key]
        score = None if measurement.score is None else round(clamp(measurement.score), 1)
        sub_scores.append(
            SubScore(
                key=key,
                label=config.label,
                description=config.description,
                score=score,
                weight=weight,
                confidence=measurement.confidence,
                sources=measurement.sources,
                missing_fields=measurement.missing_fields,
                detail=measurement.detail,
            )
        )
        if weight <= 0:
            continue
        if score is None:
            complete = False
            missing.extend(measurement.missing_fields)
            continue
        total += score * weight
        confidence += measurement.confidence * weight

    return AdapterResult(
        sub_scores=tuple(sub_scores),
        weights=weights,
        total=total if complete else None,
        confidence=confidence,
        missing_fields=unique(missing),
    )
