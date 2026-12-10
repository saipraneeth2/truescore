"""The Review Authenticity Filter flags each fake-review pattern, and flagged reviews
change the score."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from app.scoring import authenticity as auth
from app.scoring.authenticity import assess_reviews, detect_bursts, find_near_duplicate_clusters
from app.scoring.config import ScoringConfig
from app.scoring.engine import compute_true_score
from app.scoring.types import AuthenticityReport
from tests.conftest import config_from
from tests.factories import (
    BASE_TIME,
    BRAND,
    genuine_reviews,
    product,
    review,
    template_cluster,
)

MIXED = [2, 3, 2, 3, 4, 2, 3, 3, 2, 4, 3, 2, 3, 3, 2, 4, 3, 2, 3, 3]


def reasons(report: AuthenticityReport, review_id: str) -> tuple[str, ...]:
    return report.verdict_for(review_id).reasons


# --- Per-review signals ----------------------------------------------------------


def test_trusted_review_keeps_full_weight(config: ScoringConfig) -> None:
    report = assess_reviews(genuine_reviews([4, 5, 3]), BRAND, config.authenticity)
    for item in report.reviews:
        assert item.verdict.weight == 1.0
        assert item.verdict.reasons == ()
        assert not item.verdict.excluded


def test_unverified_purchase_is_down_weighted(config: ScoringConfig) -> None:
    report = assess_reviews([review("u1", 5, verified=False)], BRAND, config.authenticity)
    verdict = report.verdict_for("u1")
    assert verdict.reasons == (auth.UNVERIFIED_PURCHASE,)
    assert verdict.weight == pytest.approx(config.authenticity.signals.unverified_purchase.multiplier)


def test_new_account_is_flagged(config: ScoringConfig) -> None:
    report = assess_reviews([review("n1", 5, account_age_days=4)], BRAND, config.authenticity)
    assert reasons(report, "n1") == (auth.NEW_ACCOUNT,)


def test_account_age_is_measured_at_posting_time(config: ScoringConfig) -> None:
    limit = config.authenticity.signals.new_account.max_account_age_days
    report = assess_reviews([review("old", 5, account_age_days=limit + 1)], BRAND, config.authenticity)
    assert auth.NEW_ACCOUNT not in reasons(report, "old")


def test_reviewer_with_no_history_is_flagged(config: ScoringConfig) -> None:
    report = assess_reviews([review("h1", 5, total_reviews=1)], BRAND, config.authenticity)
    assert reasons(report, "h1") == (auth.LOW_REVIEW_HISTORY,)


def test_sockpuppet_pattern_is_excluded(config: ScoringConfig) -> None:
    """New account + no history + unverified: the classic throwaway account."""
    items = [*genuine_reviews([4, 4, 3]), review("s1", 5, verified=False, account_age_days=3, total_reviews=1)]
    report = assess_reviews(items, BRAND, config.authenticity)
    verdict = report.verdict_for("s1")
    assert set(verdict.reasons) == {auth.UNVERIFIED_PURCHASE, auth.NEW_ACCOUNT, auth.LOW_REVIEW_HISTORY}
    assert verdict.excluded
    assert report.excluded_count == 1
    assert report.excluded_by_reason[auth.NEW_ACCOUNT] == 1


@pytest.mark.parametrize(
    "text",
    [
        "I received this product for free in exchange for my honest review. Works well.",
        "Full disclosure: this was a sponsored review, but I genuinely like it.",
        "Got this for free from the brand to try out and it is fine.",
    ],
)
def test_incentive_disclosure_in_text_is_flagged(config: ScoringConfig, text: str) -> None:
    report = assess_reviews([review("i1", 5, text=text)], BRAND, config.authenticity)
    assert auth.INCENTIVIZED in reasons(report, "i1")
    assert report.verdict_for("i1").weight == pytest.approx(config.authenticity.signals.incentivized.multiplier)


def test_marketplace_incentive_flag_is_flagged(config: ScoringConfig) -> None:
    report = assess_reviews([review("i2", 5, incentive_disclosed=True)], BRAND, config.authenticity)
    assert reasons(report, "i2") == (auth.INCENTIVIZED,)


def test_gifting_to_someone_else_is_not_an_incentive(config: ScoringConfig) -> None:
    text = "I gifted one to my sister after using it for a month and she loves it too."
    report = assess_reviews([review("i3", 5, text=text)], BRAND, config.authenticity)
    assert auth.INCENTIVIZED not in reasons(report, "i3")


def test_single_brand_reviewer_is_flagged(config: ScoringConfig) -> None:
    loyalist = review("b1", 5, total_reviews=10, brand_reviews=9)
    varied = review("b2", 5, total_reviews=10, brand_reviews=2)
    newcomer = review("b3", 5, total_reviews=2, brand_reviews=2)
    report = assess_reviews([loyalist, varied, newcomer], BRAND, config.authenticity)
    assert auth.SINGLE_BRAND_REVIEWER in reasons(report, "b1")
    assert auth.SINGLE_BRAND_REVIEWER not in reasons(report, "b2")
    # Too few reviews to call it a concentration; the history signal covers this case.
    assert auth.SINGLE_BRAND_REVIEWER not in reasons(report, "b3")


# --- Group signals ----------------------------------------------------------------


def test_posting_burst_is_flagged(config: ScoringConfig) -> None:
    genuine = genuine_reviews([4] * 20)
    burst = [
        review(f"burst{i}", 5, posted_at=BASE_TIME + timedelta(days=200, hours=3 * i))
        for i in range(8)
    ]
    report = assess_reviews([*genuine, *burst], BRAND, config.authenticity)
    for item in burst:
        assert auth.POSTING_BURST in reasons(report, item.review_id)
    for item in genuine:
        assert auth.POSTING_BURST not in reasons(report, item.review_id)


def test_launch_week_is_not_a_burst(config: ScoringConfig) -> None:
    """A product whose whole history fits in one window has no 'normal rate' to exceed."""
    launch = [review(f"l{i}", 4, posted_at=BASE_TIME + timedelta(hours=4 * i)) for i in range(10)]
    assert detect_bursts(launch, config.authenticity.signals.posting_burst) == frozenset()


def test_near_duplicate_cluster_is_found(config: ScoringConfig) -> None:
    genuine = genuine_reviews([4] * 15)
    templated = template_cluster(5)
    clusters = find_near_duplicate_clusters([*genuine, *templated], config.authenticity.signals.near_duplicate_text)
    assert clusters == (frozenset(item.review_id for item in templated),)


def test_near_duplicate_cluster_is_excluded(config: ScoringConfig) -> None:
    templated = template_cluster(5)
    report = assess_reviews([*genuine_reviews(MIXED), *templated], BRAND, config.authenticity)
    for item in templated:
        verdict = report.verdict_for(item.review_id)
        assert verdict.reasons == (auth.NEAR_DUPLICATE_TEXT,)
        assert verdict.excluded
    assert report.excluded_count == len(templated)
    assert report.excluded_by_reason == {auth.NEAR_DUPLICATE_TEXT: len(templated)}


def test_two_similar_reviews_are_not_a_cluster(config: ScoringConfig) -> None:
    pair = template_cluster(2)
    report = assess_reviews([*genuine_reviews([4] * 5), *pair], BRAND, config.authenticity)
    for item in pair:
        assert auth.NEAR_DUPLICATE_TEXT not in reasons(report, item.review_id)


def test_short_reviews_are_not_clustered(config: ScoringConfig) -> None:
    short = [review(f"s{i}", 5, text="Great product!", posted_at=BASE_TIME + timedelta(days=20 * i)) for i in range(5)]
    report = assess_reviews(short, BRAND, config.authenticity)
    assert report.flagged_by_reason == {}


def test_positive_rating_spike_from_low_trust_accounts_is_flagged(config: ScoringConfig) -> None:
    genuine = genuine_reviews([1, 1, 1, 1, 1, 1, 1, 1, 2, 2])
    spike = [
        review(f"spike{i}", 5, verified=False, posted_at=BASE_TIME + timedelta(days=13 * i))
        for i in range(20)
    ]
    report = assess_reviews([*genuine, *spike], BRAND, config.authenticity)
    for item in spike:
        assert auth.RATING_SKEW in reasons(report, item.review_id)
    for item in genuine:
        assert auth.RATING_SKEW not in reasons(report, item.review_id)


def test_one_star_bombing_from_low_trust_accounts_is_flagged(config: ScoringConfig) -> None:
    genuine = genuine_reviews([5] * 20)
    bombs = [
        review(f"bomb{i}", 1, verified=False, posted_at=BASE_TIME + timedelta(days=40 * i))
        for i in range(6)
    ]
    report = assess_reviews([*genuine, *bombs], BRAND, config.authenticity)
    assert all(auth.RATING_SKEW in reasons(report, item.review_id) for item in bombs)
    assert not any(auth.RATING_SKEW in reasons(report, item.review_id) for item in genuine)


def test_ordinary_distribution_has_no_skew(config: ScoringConfig) -> None:
    report = assess_reviews(genuine_reviews([5, 4, 4, 3, 5, 2, 4, 5, 3, 4, 1, 4]), BRAND, config.authenticity)
    assert auth.RATING_SKEW not in report.flagged_by_reason


# --- Aggregation ---------------------------------------------------------------------


def test_real_user_score_is_authenticity_weighted(config: ScoringConfig) -> None:
    trusted = review("a", 5)
    unverified = review("b", 1, verified=False)
    report = assess_reviews([trusted, unverified], BRAND, config.authenticity)
    weight = config.authenticity.signals.unverified_purchase.multiplier
    mean = (5 * 1.0 + 1 * weight) / (1.0 + weight)
    assert report.real_user_score.score == pytest.approx((mean - 1) / 4 * 100)
    assert report.real_user_score.unfiltered_score == pytest.approx(50.0)


def test_confidence_comes_from_effective_sample_size(config: ScoringConfig) -> None:
    report = assess_reviews(genuine_reviews([4] * 10), BRAND, config.authenticity)
    rus = report.real_user_score
    assert rus.effective_sample_size == pytest.approx(10.0)
    assert rus.confidence == pytest.approx(10 / (10 + config.authenticity.confidence_k))
    assert rus.sufficient


def test_too_few_authentic_reviews_is_not_sufficient(config: ScoringConfig) -> None:
    items = [*genuine_reviews([4, 5]), *template_cluster(6)]
    rus = assess_reviews(items, BRAND, config.authenticity).real_user_score
    assert rus.effective_sample_size == pytest.approx(2.0)
    assert not rus.sufficient


def test_flagged_cluster_moves_the_real_user_score(config: ScoringConfig, raw_weights: dict[str, Any]) -> None:
    genuine = genuine_reviews(MIXED)
    items = [*genuine, *template_cluster(8)]
    raw_weights["authenticity"]["signals"]["near_duplicate_text"]["multiplier"] = 1.0
    filter_off = config_from(raw_weights)

    genuine_only = assess_reviews(genuine, BRAND, config.authenticity).real_user_score.score
    filtered = assess_reviews(items, BRAND, config.authenticity).real_user_score.score
    unfiltered = assess_reviews(items, BRAND, filter_off.authenticity).real_user_score.score

    assert genuine_only is not None and filtered is not None and unfiltered is not None
    assert filtered == pytest.approx(genuine_only)
    assert unfiltered - filtered > 15


def test_flagged_cluster_moves_the_final_true_score(config: ScoringConfig, raw_weights: dict[str, Any]) -> None:
    raw_weights["authenticity"]["signals"]["near_duplicate_text"]["multiplier"] = 1.0
    filter_off = config_from(raw_weights)
    texts = [
        f"{base} It was worth the money overall." if index % 2 else base
        for index, base in enumerate(item.body for item in genuine_reviews(MIXED))
    ]
    item = product("personal_care", {}, [*genuine_reviews(MIXED, texts=texts), *template_cluster(8)])

    with_filter = compute_true_score(item, config)
    without_filter = compute_true_score(item, filter_off)

    assert with_filter.true_score is not None and without_filter.true_score is not None
    assert without_filter.true_score > with_filter.true_score
    assert with_filter.review_stats.excluded == 8
    assert without_filter.review_stats.excluded == 0
