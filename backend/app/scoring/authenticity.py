"""Review Authenticity Filter.

Runs before any review counts toward a score. Every review starts with an
authenticity weight of 1.0; each signal that fires multiplies it by that signal's
configured multiplier. A review whose final weight falls below the exclusion
threshold is excluded and counted in the tally shown to the user. The rest count
toward the Real User Score in proportion to their weight.

Signals (codes match the keys under authenticity.signals in weights.yaml):

- unverified_purchase   the marketplace could not confirm a purchase
- new_account           the account was younger than N days when it posted
- low_review_history    the reviewer has written (almost) no other reviews
- posting_burst         posted in a window far denser than the product's normal rate
- near_duplicate_text   text clusters with other reviews of the same product
- rating_skew           part of the lower-trust side of a polarized 1/5-star spike
- incentivized          a free or discounted product was disclosed
- single_brand_reviewer most of the reviewer's reviews are for this brand

Everything here is pure: no I/O, no clock, no randomness.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence

from app.scoring.config import (
    AuthenticityConfig,
    NearDuplicateSignal,
    PostingBurstSignal,
    RatingSkewSignal,
)
from app.scoring.text import PhraseMatcher, jaccard, shingles
from app.scoring.types import (
    AuthenticityReport,
    RealUserScore,
    ReviewerProfile,
    ReviewInput,
    ReviewVerdict,
    WeightedReview,
)

UNVERIFIED_PURCHASE = "unverified_purchase"
NEW_ACCOUNT = "new_account"
LOW_REVIEW_HISTORY = "low_review_history"
POSTING_BURST = "posting_burst"
NEAR_DUPLICATE_TEXT = "near_duplicate_text"
RATING_SKEW = "rating_skew"
INCENTIVIZED = "incentivized"
SINGLE_BRAND_REVIEWER = "single_brand_reviewer"

SIGNAL_CODES: tuple[str, ...] = (
    UNVERIFIED_PURCHASE,
    NEW_ACCOUNT,
    LOW_REVIEW_HISTORY,
    POSTING_BURST,
    NEAR_DUPLICATE_TEXT,
    RATING_SKEW,
    INCENTIVIZED,
    SINGLE_BRAND_REVIEWER,
)

_SECONDS_PER_DAY = 86_400.0
_SECONDS_PER_HOUR = 3_600.0


def account_age_days(review: ReviewInput) -> float:
    """Age of the reviewer's account at the moment the review was posted."""
    delta = review.posted_at - review.reviewer.account_created_at
    return delta.total_seconds() / _SECONDS_PER_DAY


def brand_share(reviewer: ReviewerProfile, brand: str) -> float | None:
    """Fraction of the reviewer's reviews that are for ``brand``."""
    if reviewer.total_reviews <= 0:
        return None
    count = reviewer.brand_review_counts.get(brand, 0)
    return min(1.0, count / reviewer.total_reviews)


def rating_to_score(mean_rating: float) -> float:
    """Map a 1-5 star mean onto 0-100."""
    return (mean_rating - 1.0) / 4.0 * 100.0


def detect_bursts(reviews: Sequence[ReviewInput], signal: PostingBurstSignal) -> frozenset[str]:
    """Reviews posted inside an abnormally dense window.

    For each review, count the reviews posted within window_hours centred on it. The
    window is a burst when that count reaches min_reviews and is at least
    rate_multiple times what the product's own average posting rate predicts for a
    window that long. A product whose whole history fits in one window (a launch)
    therefore never trips it.
    """
    count = len(reviews)
    if count < signal.min_reviews:
        return frozenset()
    ordered = sorted(reviews, key=lambda review: review.posted_at)
    hours = [review.posted_at.timestamp() / _SECONDS_PER_HOUR for review in ordered]
    span = max(hours[-1] - hours[0], signal.window_hours)
    expected = count * signal.window_hours / span
    threshold = max(float(signal.min_reviews), signal.rate_multiple * expected)
    half = signal.window_hours / 2.0

    flagged: set[str] = set()
    low = 0
    high = 0
    for index, moment in enumerate(hours):
        while hours[low] < moment - half:
            low += 1
        while high < count and hours[high] <= moment + half:
            high += 1
        if high - low >= threshold:
            flagged.add(ordered[index].review_id)
    return frozenset(flagged)


def find_near_duplicate_clusters(
    reviews: Sequence[ReviewInput], signal: NearDuplicateSignal
) -> tuple[frozenset[str], ...]:
    """Groups of reviews whose text is near-identical (character-shingle Jaccard).

    Reviews link when their similarity reaches similarity_threshold; linked reviews
    form clusters (single-link), and clusters of at least min_cluster_size are
    returned. Very short texts are skipped: "Great product" says too little to judge.
    """
    eligible = [
        (review.review_id, shingles(review.text, signal.shingle_size))
        for review in reviews
        if len(review.text) >= signal.min_text_length
    ]
    parent = list(range(len(eligible)))

    def root(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for left in range(len(eligible)):
        for right in range(left + 1, len(eligible)):
            if jaccard(eligible[left][1], eligible[right][1]) >= signal.similarity_threshold:
                parent[root(left)] = root(right)

    groups: dict[int, set[str]] = {}
    for index, (review_id, _) in enumerate(eligible):
        groups.setdefault(root(index), set()).add(review_id)
    clusters = [
        frozenset(members) for members in groups.values() if len(members) >= signal.min_cluster_size
    ]
    return tuple(sorted(clusters, key=lambda members: sorted(members)))


def detect_rating_skew(
    reviews: Sequence[ReviewInput], trust: Mapping[str, float], signal: RatingSkewSignal
) -> frozenset[str]:
    """The lower-trust side of a polarized (bimodal) rating distribution.

    A distribution is polarized when 1- and 5-star reviews together make up at least
    extreme_share_min of all reviews and the smaller of the two extremes still holds
    minority_share_min. Organic opinion rarely splits that hard; a paid 5-star flood
    on a weak product (or a 1-star bombing of a good one) does. The side whose
    reviewers carry less trust from the other signals is the suspected spike. On a
    tie, the larger side is.
    """
    count = len(reviews)
    if count < signal.min_reviews:
        return frozenset()
    ratings = Counter(review.rating for review in reviews)
    share_one = ratings[1] / count
    share_five = ratings[5] / count
    if share_one + share_five < signal.extreme_share_min:
        return frozenset()
    if min(share_one, share_five) < signal.minority_share_min:
        return frozenset()

    def mean_trust(star: int) -> float:
        values = [trust[review.review_id] for review in reviews if review.rating == star]
        return sum(values) / len(values)

    trust_one = mean_trust(1)
    trust_five = mean_trust(5)
    if trust_five < trust_one:
        spike = 5
    elif trust_one < trust_five:
        spike = 1
    else:
        spike = 5 if ratings[5] >= ratings[1] else 1
    return frozenset(review.review_id for review in reviews if review.rating == spike)


def compute_real_user_score(
    items: Sequence[WeightedReview], config: AuthenticityConfig
) -> RealUserScore:
    """Authenticity-weighted mean rating with a confidence from effective sample size.

    n_eff = (sum w)^2 / sum(w^2) (Kish). confidence = n_eff / (n_eff + confidence_k).
    No prior, no shrinkage: with too few authentic reviews the score is reported as
    insufficient instead of being pulled toward a guess.
    """
    unfiltered = (
        rating_to_score(sum(item.review.rating for item in items) / len(items)) if items else None
    )
    included = [item for item in items if not item.verdict.excluded]
    total_weight = sum(item.verdict.weight for item in included)
    squared = sum(item.verdict.weight**2 for item in included)
    if total_weight <= 0 or squared <= 0:
        return RealUserScore(
            score=None,
            unfiltered_score=unfiltered,
            effective_sample_size=0.0,
            confidence=0.0,
            sufficient=False,
            minimum_effective_reviews=config.min_effective_reviews,
        )
    mean_rating = sum(item.verdict.weight * item.review.rating for item in included) / total_weight
    effective = total_weight**2 / squared
    return RealUserScore(
        score=rating_to_score(mean_rating),
        unfiltered_score=unfiltered,
        effective_sample_size=effective,
        confidence=effective / (effective + config.confidence_k),
        sufficient=effective >= config.min_effective_reviews,
        minimum_effective_reviews=config.min_effective_reviews,
    )


def assess_reviews(
    reviews: Sequence[ReviewInput], brand: str, config: AuthenticityConfig
) -> AuthenticityReport:
    """Weigh every review of one product and aggregate the Real User Score."""
    signals = config.signals
    reasons: dict[str, list[str]] = {review.review_id: [] for review in reviews}
    weights: dict[str, float] = {review.review_id: 1.0 for review in reviews}

    def flag(review_id: str, code: str, multiplier: float) -> None:
        reasons[review_id].append(code)
        weights[review_id] *= multiplier

    incentive_matcher = PhraseMatcher(signals.incentivized.phrases)
    for review in reviews:
        review_id = review.review_id
        if not review.verified_purchase:
            flag(review_id, UNVERIFIED_PURCHASE, signals.unverified_purchase.multiplier)
        if account_age_days(review) < signals.new_account.max_account_age_days:
            flag(review_id, NEW_ACCOUNT, signals.new_account.multiplier)
        if review.reviewer.total_reviews <= signals.low_review_history.max_reviews:
            flag(review_id, LOW_REVIEW_HISTORY, signals.low_review_history.multiplier)
        if review.incentive_disclosed or incentive_matcher.matches(review.text):
            flag(review_id, INCENTIVIZED, signals.incentivized.multiplier)
        concentration = signals.single_brand_reviewer
        share = brand_share(review.reviewer, brand)
        if (
            share is not None
            and review.reviewer.total_reviews >= concentration.min_reviews
            and share >= concentration.share_threshold
        ):
            flag(review_id, SINGLE_BRAND_REVIEWER, concentration.multiplier)

    for review_id in detect_bursts(reviews, signals.posting_burst):
        flag(review_id, POSTING_BURST, signals.posting_burst.multiplier)

    for cluster in find_near_duplicate_clusters(reviews, signals.near_duplicate_text):
        for review_id in cluster:
            flag(review_id, NEAR_DUPLICATE_TEXT, signals.near_duplicate_text.multiplier)

    trust_before_skew = dict(weights)
    for review_id in detect_rating_skew(reviews, trust_before_skew, signals.rating_skew):
        flag(review_id, RATING_SKEW, signals.rating_skew.multiplier)

    items: list[WeightedReview] = []
    for review in reviews:
        weight = min(1.0, max(0.0, weights[review.review_id]))
        ordered_reasons = tuple(code for code in SIGNAL_CODES if code in reasons[review.review_id])
        items.append(
            WeightedReview(
                review=review,
                verdict=ReviewVerdict(
                    review_id=review.review_id,
                    weight=weight,
                    excluded=weight < config.exclusion_threshold,
                    reasons=ordered_reasons,
                ),
            )
        )

    excluded_by_reason: Counter[str] = Counter()
    flagged_by_reason: Counter[str] = Counter()
    review_sources: Counter[str] = Counter()
    for item in items:
        flagged_by_reason.update(item.verdict.reasons)
        if item.verdict.excluded:
            excluded_by_reason.update(item.verdict.reasons)
        else:
            review_sources[item.review.source] += 1

    excluded_count = sum(1 for item in items if item.verdict.excluded)
    down_weighted = sum(
        1 for item in items if not item.verdict.excluded and item.verdict.weight < 1.0
    )
    return AuthenticityReport(
        reviews=tuple(items),
        total_count=len(items),
        included_count=len(items) - excluded_count,
        excluded_count=excluded_count,
        down_weighted_count=down_weighted,
        excluded_by_reason={code: excluded_by_reason[code] for code in SIGNAL_CODES if excluded_by_reason[code]},
        flagged_by_reason={code: flagged_by_reason[code] for code in SIGNAL_CODES if flagged_by_reason[code]},
        exclusion_threshold=config.exclusion_threshold,
        real_user_score=compute_real_user_score(items, config),
        review_sources=dict(sorted(review_sources.items())),
    )
