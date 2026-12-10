"""The synthetic dataset: its shape, its planted fakes, and what the filter makes of them."""

from __future__ import annotations

from collections import Counter

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.ingestion.loader import ingest
from app.models import Product, Review, ScoreRecord
from app.scoring import authenticity as auth
from app.scoring.config import ScoringConfig
from app.scoring.types import ReviewVerdict, ScoreResult
from app.seed.catalog import (
    BOMB,
    BRAND_LOYALIST,
    BURST,
    INCENTIVIZED,
    PATTERNS,
    SOCKPUPPET,
    SPIKE,
    TEMPLATE,
)
from app.seed.seed_data import SyntheticDataset, SyntheticSource, generate_dataset
from app.services.scoring import current_score, evaluate, load_product_by_barcode, product_query

EXPECTED_SIGNAL = {
    SOCKPUPPET: auth.NEW_ACCOUNT,
    BURST: auth.POSTING_BURST,
    TEMPLATE: auth.NEAR_DUPLICATE_TEXT,
    SPIKE: auth.RATING_SKEW,
    INCENTIVIZED: auth.INCENTIVIZED,
    BRAND_LOYALIST: auth.SINGLE_BRAND_REVIEWER,
    BOMB: auth.POSTING_BURST,
}


def valid_ean13(code: str) -> bool:
    if len(code) != 13 or not code.isdigit():
        return False
    total = sum(int(digit) * (3 if index % 2 else 1) for index, digit in enumerate(code[:12]))
    return (10 - total % 10) % 10 == int(code[12])


@pytest.fixture(scope="module")
def results(seeded_engine: Engine, config: ScoringConfig) -> dict[str, ScoreResult]:
    """Engine output for every seeded product, keyed by barcode."""
    with Session(seeded_engine) as session:
        return {product.barcode: evaluate(product, config) for product in session.scalars(product_query())}


@pytest.fixture(scope="module")
def verdicts(results: dict[str, ScoreResult]) -> dict[str, ReviewVerdict]:
    return {verdict.review_id: verdict for result in results.values() for verdict in result.review_verdicts}


def test_dataset_has_60_products_and_1500_reviews(dataset: SyntheticDataset) -> None:
    assert len(dataset.products) == 60
    assert len(dataset.reviews) == 1500
    assert Counter(product.category for product in dataset.products) == {
        "food": 20,
        "electronics": 20,
        "personal_care": 20,
    }
    barcodes = [product.barcode for product in dataset.products]
    assert len(set(barcodes)) == 60
    assert all(valid_ean13(code) and code.startswith("20") for code in barcodes)


def test_dataset_is_internally_consistent(dataset: SyntheticDataset) -> None:
    barcodes = {product.barcode for product in dataset.products}
    reviewers = {reviewer.external_id: reviewer for reviewer in dataset.reviewers}
    brands = {brand.name for brand in dataset.brands}
    assert {product.brand for product in dataset.products} <= brands
    for review in dataset.reviews:
        assert review.product_barcode in barcodes
        assert 1 <= review.rating <= 5
        reviewer = reviewers[review.reviewer_external_id]
        assert reviewer.account_created_at < review.posted_at
        assert reviewer.total_reviews >= sum(reviewer.brand_review_counts.values())


def test_generation_is_deterministic(dataset: SyntheticDataset) -> None:
    assert generate_dataset() == dataset


def test_every_pattern_is_planted(dataset: SyntheticDataset) -> None:
    planted = Counter(dataset.planted.values())
    assert set(planted) == set(PATTERNS)
    assert 150 <= sum(planted.values()) <= 250


@pytest.mark.parametrize("pattern", PATTERNS)
def test_each_planted_pattern_is_flagged_by_its_signal(
    pattern: str, dataset: SyntheticDataset, verdicts: dict[str, ReviewVerdict]
) -> None:
    review_ids = [review_id for review_id, planted in dataset.planted.items() if planted == pattern]
    assert review_ids
    for review_id in review_ids:
        verdict = verdicts[review_id]
        assert EXPECTED_SIGNAL[pattern] in verdict.reasons, (review_id, verdict.reasons)
        assert verdict.weight < 1.0


def test_most_planted_reviews_are_excluded(dataset: SyntheticDataset, verdicts: dict[str, ReviewVerdict]) -> None:
    excluded = sum(1 for review_id in dataset.planted if verdicts[review_id].excluded)
    assert excluded / len(dataset.planted) >= 0.6


def test_genuine_reviews_survive_the_filter(dataset: SyntheticDataset, verdicts: dict[str, ReviewVerdict]) -> None:
    genuine = [verdict for review_id, verdict in verdicts.items() if review_id not in dataset.planted]
    assert len(genuine) == 1500 - len(dataset.planted)
    assert sum(1 for verdict in genuine if verdict.excluded) / len(genuine) <= 0.01
    assert not any(auth.NEAR_DUPLICATE_TEXT in verdict.reasons for verdict in genuine)


def test_fake_campaigns_move_scores_the_right_way(dataset: SyntheticDataset, results: dict[str, ScoreResult]) -> None:
    boosted = results[dataset.barcodes["voltix-sound-buds"]].review_stats
    bombed = results[dataset.barcodes["kestrin-phone-x"]].review_stats
    assert boosted.real_user_score is not None and boosted.unfiltered_real_user_score is not None
    assert bombed.real_user_score is not None and bombed.unfiltered_real_user_score is not None
    assert boosted.unfiltered_real_user_score - boosted.real_user_score >= 15  # fake praise removed
    assert bombed.real_user_score - bombed.unfiltered_real_user_score >= 15  # 1-star bombing removed


@pytest.mark.parametrize(
    ("key", "missing"),
    [
        ("ancient-grain-granola", "ingredients"),
        ("quillon-note-air", "benchmarks"),
        ("scalp-care-shampoo", "reviews"),
        ("echoline-air-2", "reviews"),
    ],
)
def test_demo_products_with_thin_data_are_not_scored(
    dataset: SyntheticDataset, results: dict[str, ScoreResult], key: str, missing: str
) -> None:
    result = results[dataset.barcodes[key]]
    assert result.status == "insufficient_data"
    assert result.true_score is None
    assert missing in result.missing_fields


def test_most_products_get_a_score(results: dict[str, ScoreResult]) -> None:
    scored = [result for result in results.values() if result.true_score is not None]
    assert len(scored) == 56
    assert {result.band.key for result in scored if result.band} == {"red", "amber", "green"}


def test_reingesting_the_same_data_reuses_stored_scores(
    seeded_engine: Engine, dataset: SyntheticDataset, config: ScoringConfig
) -> None:
    barcode = dataset.barcodes["oat-harvest-rolled-oats"]
    with Session(seeded_engine) as session:
        product = load_product_by_barcode(session, barcode)
        assert product is not None
        before = current_score(session, product, config).id
        updated_at = product.updated_at
        session.commit()

    with Session(seeded_engine) as session:
        ingest(session, SyntheticSource(dataset))
        session.commit()

    with Session(seeded_engine) as session:
        product = load_product_by_barcode(session, barcode)
        assert product is not None
        assert product.updated_at == updated_at
        assert current_score(session, product, config).id == before
        assert session.scalar(select(func.count()).select_from(Review)) == 1500
        assert session.scalar(select(func.count()).select_from(Product)) == 60
        records = session.scalar(
            select(func.count())
            .select_from(ScoreRecord)
            .where(ScoreRecord.product_id == product.id, ScoreRecord.config_hash == config.config_hash)
        )
        assert records == 1
