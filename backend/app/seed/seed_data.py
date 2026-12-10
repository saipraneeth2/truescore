"""Synthetic MVP dataset and the one-command database seed.

    python -m app.seed.seed_data            # drop, recreate, load, score
    python -m app.seed.seed_data --keep     # upsert into existing tables instead

Generates 60 products (20 food, 20 electronics, 20 personal care) and exactly 1,500
reviews. About one review in eight is a planted fake following one of the patterns in
app.seed.catalog.PATTERNS; the dataset records which, so tests can check the
authenticity filter catches each one. Generation is deterministic.
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db import make_engine
from app.ingestion.base import SourceBrand, SourceProduct, SourceReview, SourceReviewer
from app.ingestion.loader import IngestStats, ingest
from app.models import Base, Product
from app.scoring.config import ScoringConfig, load_config
from app.seed.catalog import (
    BOMB,
    BRAND_LOYALIST,
    BRANDS,
    BURST,
    INCENTIVIZED,
    PRODUCTS,
    SERVICE_REGISTRY,
    SOCKPUPPET,
    SPIKE,
    TEMPLATE,
    ProductSpec,
    ean13,
)
from app.seed.review_text import fake_text, genuine_text
from app.services.scoring import current_scores, product_query
from app.settings import get_settings

SEED = 20261201
REFERENCE_NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
TOTAL_REVIEWS = 1500
MARKETPLACES = (("ShopLane reviews", 0.6), ("CartHub reviews", 0.4))


@dataclass(frozen=True)
class SyntheticDataset:
    brands: tuple[SourceBrand, ...]
    products: tuple[SourceProduct, ...]
    reviewers: tuple[SourceReviewer, ...]
    reviews: tuple[SourceReview, ...]
    planted: Mapping[str, str]
    """Review external id -> fake-review pattern. Genuine reviews are absent."""
    barcodes: Mapping[str, str]
    """Catalog key -> barcode."""


@dataclass
class _Reviewer:
    external_id: str
    created: datetime
    total: int
    brands: dict[str, int] = field(default_factory=dict)
    in_dataset: int = 0
    genuine: bool = True


class _ReviewerPool:
    """Creates reviewer accounts. Genuine accounts are sometimes reused across
    products (never twice for one brand); every fake review gets a fresh account."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.accounts: list[_Reviewer] = []
        self._reusable: list[_Reviewer] = []

    def _new(self, created: datetime, total: int, genuine: bool) -> _Reviewer:
        account = _Reviewer(f"usr-{len(self.accounts) + 1:05d}", created, total, genuine=genuine)
        self.accounts.append(account)
        return account

    def genuine(self, brand: str, posted_at: datetime) -> _Reviewer:
        rng = self.rng
        if self._reusable and rng.random() < 0.3:
            for _ in range(4):
                candidate = rng.choice(self._reusable)
                if brand not in candidate.brands and candidate.created <= posted_at - timedelta(days=60):
                    candidate.brands[brand] = 1
                    candidate.in_dataset += 1
                    return candidate
        created = posted_at - timedelta(days=rng.uniform(90, 3200))
        total = 1 if rng.random() < 0.06 else int(math.exp(rng.uniform(math.log(3), math.log(180))))
        account = self._new(created, total, genuine=True)
        account.brands[brand] = 1
        account.in_dataset = 1
        if total >= 3:
            self._reusable.append(account)
        return account

    def fake(self, pattern: str, brand: str, posted_at: datetime) -> _Reviewer:
        rng = self.rng
        if pattern == SOCKPUPPET:
            created, total, brand_count = posted_at - timedelta(days=rng.uniform(1, 20)), 1, 1
        elif pattern == BURST:
            created, total, brand_count = posted_at - timedelta(days=rng.uniform(3, 25)), rng.randint(1, 3), 1
        elif pattern == BOMB:
            created, total, brand_count = posted_at - timedelta(days=rng.uniform(1, 15)), rng.randint(1, 2), 1
        elif pattern == TEMPLATE:
            created, total, brand_count = posted_at - timedelta(days=rng.uniform(200, 900)), rng.randint(6, 30), 1
        elif pattern == SPIKE:
            created, total, brand_count = posted_at - timedelta(days=rng.uniform(60, 400)), rng.randint(3, 12), 1
        elif pattern == INCENTIVIZED:
            created, total = posted_at - timedelta(days=rng.uniform(150, 1500)), rng.randint(15, 120)
            brand_count = rng.randint(1, 2)
        elif pattern == BRAND_LOYALIST:
            created, total = posted_at - timedelta(days=rng.uniform(300, 1500)), rng.randint(8, 20)
            brand_count = total - rng.randint(0, 1)
        else:
            raise ValueError(f"unknown pattern {pattern!r}")
        account = self._new(created, total, genuine=False)
        account.brands[brand] = brand_count
        account.in_dataset = 1
        return account

    def records(self) -> tuple[SourceReviewer, ...]:
        return tuple(
            SourceReviewer(
                external_id=account.external_id,
                account_created_at=account.created,
                total_reviews=max(account.total, account.in_dataset, sum(account.brands.values())),
                brand_review_counts=dict(account.brands),
            )
            for account in self.accounts
        )


def genuine_counts(specs: Sequence[ProductSpec], total: int) -> dict[str, int]:
    """Genuine reviews per product, so that genuine plus planted reviews equal ``total``.

    Products with fixed genuine ratings keep exactly that many; the rest share what is
    left in proportion to popularity (largest-remainder rounding).
    """
    planted = sum(count for spec in specs for _, count in spec.plan)
    fixed = {spec.key: len(spec.genuine_ratings) for spec in specs if spec.genuine_ratings is not None}
    remaining = total - planted - sum(fixed.values())
    flexible = [spec for spec in specs if spec.genuine_ratings is None]
    weight = sum(spec.popularity for spec in flexible)
    if remaining < len(flexible) or weight <= 0:
        raise ValueError("not enough reviews left for every product")
    exact = {spec.key: remaining * spec.popularity / weight for spec in flexible}
    counts = {key: math.floor(value) for key, value in exact.items()}
    shortfall = remaining - sum(counts.values())
    by_remainder = sorted(exact, key=lambda key: (-(exact[key] - counts[key]), key))
    for key in by_remainder[:shortfall]:
        counts[key] += 1
    return {**counts, **fixed}


def _marketplace(rng: random.Random) -> str:
    roll = rng.random()
    cumulative = 0.0
    for name, share in MARKETPLACES:
        cumulative += share
        if roll < cumulative:
            return name
    return MARKETPLACES[-1][0]


def _posted(launch: datetime, start_days: float, end_days: float, rng: random.Random) -> datetime:
    moment = launch + timedelta(days=rng.uniform(start_days, end_days))
    return min(moment, REFERENCE_NOW - timedelta(hours=1))


def _fake_posted(pattern: str, launch: datetime, life: float, rng: random.Random) -> datetime:
    if pattern == BURST:
        return launch + timedelta(days=life * 0.55, hours=rng.uniform(0, 30))
    if pattern == BOMB:
        return launch + timedelta(days=life * 0.7, hours=rng.uniform(0, 20))
    if pattern == SOCKPUPPET:
        return _posted(launch, 1, max(2.0, life * 0.3), rng)
    if pattern == INCENTIVIZED:
        return _posted(launch, 3, max(4.0, life * 0.5), rng)
    return _posted(launch, 5, life - 2, rng)


def generate_dataset(seed: int = SEED) -> SyntheticDataset:
    master = random.Random(seed)
    pool = _ReviewerPool(master)
    counts = genuine_counts(PRODUCTS, TOTAL_REVIEWS)

    products: list[SourceProduct] = []
    reviews: list[SourceReview] = []
    planted: dict[str, str] = {}
    barcodes: dict[str, str] = {}
    review_accounts: list[tuple[SourceReview, _Reviewer]] = []

    for index, spec in enumerate(PRODUCTS, start=1):
        rng = random.Random(f"{seed}:{spec.key}")
        barcode = ean13(index)
        barcodes[spec.key] = barcode
        products.append(
            SourceProduct(
                barcode=barcode,
                name=spec.name,
                brand=spec.brand,
                category=spec.category,
                subcategory=spec.subcategory,
                price_cents=round(spec.price * 100),
                currency="USD",
                description=spec.description,
                attributes=spec.attributes,
                field_sources=spec.field_sources,
            )
        )
        life = float(spec.launched_days_ago or rng.randint(220, 720))
        launch = REFERENCE_NOW - timedelta(days=life)

        if spec.genuine_ratings is not None:
            ratings = list(spec.genuine_ratings)
        else:
            ratings = [
                max(1, min(5, round(rng.gauss(spec.quality, 0.85)))) for _ in range(counts[spec.key])
            ]
        number = 0
        for rating in ratings:
            number += 1
            posted_at = _posted(launch, 2, life - 1, rng)
            account = pool.genuine(spec.brand, posted_at)
            title, body = genuine_text(rng, spec, rating)
            review = SourceReview(
                external_id=f"rv-{index:02d}-{number:03d}",
                product_barcode=barcode,
                reviewer_external_id=account.external_id,
                rating=rating,
                title=title,
                body=body,
                posted_at=posted_at,
                verified_purchase=rng.random() < 0.92,
                incentive_disclosed=False,
                source_name=_marketplace(rng),
            )
            review_accounts.append((review, account))

        template_index = rng.randrange(3)
        for pattern, count in spec.plan:
            for fake_index in range(count):
                number += 1
                posted_at = _fake_posted(pattern, launch, life, rng)
                account = pool.fake(pattern, spec.brand, posted_at)
                title, body = fake_text(rng, spec, pattern, fake_index, template_index)
                if pattern == BOMB:
                    rating = 1
                elif pattern == INCENTIVIZED:
                    rating = rng.choice((4, 5, 5))
                else:
                    rating = 5
                if pattern in (INCENTIVIZED, BRAND_LOYALIST):
                    verified = fake_index % 2 == 0
                else:
                    verified = pattern == TEMPLATE
                external_id = f"rv-{index:02d}-{number:03d}"
                review = SourceReview(
                    external_id=external_id,
                    product_barcode=barcode,
                    reviewer_external_id=account.external_id,
                    rating=rating,
                    title=title,
                    body=body,
                    posted_at=posted_at,
                    verified_purchase=verified,
                    incentive_disclosed=pattern == INCENTIVIZED and fake_index % 2 == 0,
                    source_name=_marketplace(rng),
                )
                review_accounts.append((review, account))
                planted[external_id] = pattern

    reviews = [review for review, _ in review_accounts]
    if len(reviews) != TOTAL_REVIEWS:
        raise AssertionError(f"generated {len(reviews)} reviews, expected {TOTAL_REVIEWS}")

    brands = tuple(
        SourceBrand(
            name=brand.name,
            service_resolution_rate=brand.resolution_rate,
            service_response_hours=brand.response_hours,
            service_sources=(SERVICE_REGISTRY,),
        )
        for brand in BRANDS
    )
    return SyntheticDataset(
        brands=brands,
        products=tuple(products),
        reviewers=pool.records(),
        reviews=tuple(reviews),
        planted=planted,
        barcodes=barcodes,
    )


class SyntheticSource:
    """The synthetic dataset as a ProductSource."""

    name = "synthetic"

    def __init__(self, dataset: SyntheticDataset | None = None) -> None:
        self.dataset = dataset or generate_dataset()

    def brands(self) -> Iterable[SourceBrand]:
        return self.dataset.brands

    def products(self) -> Iterable[SourceProduct]:
        return self.dataset.products

    def reviewers(self) -> Iterable[SourceReviewer]:
        return self.dataset.reviewers

    def reviews(self) -> Iterable[SourceReview]:
        return self.dataset.reviews


@dataclass(frozen=True)
class SeedSummaryRow:
    barcode: str
    name: str
    category: str
    status: str
    true_score: int | None
    excluded: int
    reviews: int


@dataclass(frozen=True)
class SeedReport:
    stats: IngestStats
    rows: tuple[SeedSummaryRow, ...]


def seed_database(engine: Engine, config: ScoringConfig, *, reset: bool = True, dataset: SyntheticDataset | None = None) -> SeedReport:
    """Load the synthetic dataset and store a current score for every product."""
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        stats = ingest(session, SyntheticSource(dataset))
        products = list(session.scalars(product_query().order_by(Product.id)))
        records = current_scores(session, products, config)
        session.commit()
        rows = tuple(
            SeedSummaryRow(
                barcode=product.barcode,
                name=product.name,
                category=product.category,
                status=records[product.id].status,
                true_score=records[product.id].true_score,
                excluded=int(records[product.id].payload["excludedReviewCount"]),
                reviews=int(records[product.id].payload["reviewCount"]),
            )
            for product in products
        )
    return SeedReport(stats=stats, rows=rows)


def main(argv: Sequence[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        prog="python -m app.seed.seed_data",
        description="Load the synthetic TrueScore dataset and score every product.",
    )
    parser.add_argument("--database-url", default=settings.database_url, help="defaults to $DATABASE_URL")
    parser.add_argument("--keep", action="store_true", help="upsert into existing tables instead of recreating them")
    args = parser.parse_args(argv)

    engine = make_engine(args.database_url)
    report = seed_database(engine, load_config(settings.weights_path), reset=not args.keep)
    engine.dispose()

    stats = report.stats
    print(
        f"Loaded {stats.brands} brands, {stats.products} products, "
        f"{stats.reviewers} reviewers and {stats.reviews} reviews."
    )
    print(f"{'Barcode':<14} {'Score':>6} {'Excl':>5} {'Revs':>5}  Product")
    for row in report.rows:
        score = str(row.true_score) if row.true_score is not None else "n/a"
        print(f"{row.barcode:<14} {score:>6} {row.excluded:>5} {row.reviews:>5}  {row.name} ({row.category})")
    insufficient = sum(1 for row in report.rows if row.status == "insufficient_data")
    print(f"{len(report.rows) - insufficient} products scored, {insufficient} with insufficient data.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
