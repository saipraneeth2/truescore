"""HTTP API against the seeded database."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.main import create_app
from app.scoring.config import DEFAULT_WEIGHTS_PATH
from app.seed.seed_data import SyntheticDataset
from app.settings import Settings

SCORE_KEYS = {"sources", "excludedReviewCount", "confidence", "methodologyVersion", "trueScore", "band", "bandLabel", "verdict", "lastUpdated"}


def make_client(engine: Engine, weights_path: Path) -> TestClient:
    settings = Settings(database_url="sqlite://", weights_path=weights_path, cors_origins=("*",))
    return TestClient(create_app(settings, engine=engine))


@pytest.fixture(scope="module")
def client(seeded_engine: Engine) -> Iterator[TestClient]:
    with make_client(seeded_engine, DEFAULT_WEIGHTS_PATH) as test_client:
        yield test_client


def product_id(client: TestClient, barcode: str) -> int:
    response = client.get(f"/api/v1/products/barcode/{barcode}")
    assert response.status_code == 200, response.text
    return int(response.json()["id"])


def assert_score_payload(score: dict[str, Any]) -> None:
    assert SCORE_KEYS <= set(score)
    assert isinstance(score["sources"], list) and score["sources"]
    assert isinstance(score["excludedReviewCount"], int)
    assert 0 <= score["confidence"] <= 1
    assert score["methodologyVersion"]


def test_health(client: TestClient) -> None:
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["products"] == 60


def test_barcode_lookup_returns_a_scored_product(client: TestClient, dataset: SyntheticDataset) -> None:
    response = client.get(f"/api/v1/products/barcode/{dataset.barcodes['oat-harvest-rolled-oats']}")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Oat Harvest Rolled Oats"
    assert body["brand"] == "Northfield Mills"
    assert body["price"] == 4.29
    score = body["score"]
    assert_score_payload(score)
    assert score["status"] == "scored"
    assert 0 <= score["trueScore"] <= 100
    assert score["band"] in {"red", "amber", "green"}
    assert score["bandLabel"]


def test_unknown_barcode_is_404(client: TestClient) -> None:
    response = client.get("/api/v1/products/barcode/0000000000000")
    assert response.status_code == 404
    assert "0000000000000" in response.json()["detail"]


def test_missing_ingredients_returns_insufficient_data(client: TestClient, dataset: SyntheticDataset) -> None:
    """Acceptance criterion 3."""
    pid = product_id(client, dataset.barcodes["ancient-grain-granola"])
    body = client.get(f"/api/v1/products/{pid}/score").json()
    assert body["status"] == "insufficient_data"
    assert body["trueScore"] is None
    assert body["band"] is None
    assert body["missingFields"] == ["ingredients"]
    assert body["verdict"] == "Insufficient data: missing ingredients."
    assert body["insufficientReasons"] == ["Missing ingredients."]
    assert_score_payload(body)
    ingredient = next(sub for sub in body["subScores"] if sub["key"] == "ingredient_quality")
    assert ingredient["score"] is None and ingredient["missingFields"] == ["ingredients"]


def test_search_by_text(client: TestClient) -> None:
    body = client.get("/api/v1/products", params={"q": "yogurt"}).json()
    names = [item["name"] for item in body["items"]]
    assert len(names) == 5
    assert all("Yogurt" in name or "Skyr" in name for name in names)
    for item in body["items"]:
        assert_score_payload(item["score"])


def test_search_matches_every_word_across_fields(client: TestClient) -> None:
    body = client.get("/api/v1/products", params={"q": "kestrin laptops"}).json()
    assert [item["name"] for item in body["items"]] == ["Kestrin Book 14"]


def test_search_by_barcode(client: TestClient, dataset: SyntheticDataset) -> None:
    barcode = dataset.barcodes["kestrin-phone-x"]
    body = client.get("/api/v1/products", params={"q": barcode}).json()
    assert [item["barcode"] for item in body["items"]] == [barcode]


def test_search_treats_wildcards_literally(client: TestClient) -> None:
    percent = client.get("/api/v1/products", params={"q": "%"}).json()["items"]
    assert [item["name"] for item in percent] == ["Plain Greek Yogurt 2%"]
    assert client.get("/api/v1/products", params={"q": "_"}).json()["items"] == []


def test_search_filters_by_category(client: TestClient) -> None:
    body = client.get("/api/v1/products", params={"category": "electronics", "limit": 60}).json()
    assert len(body["items"]) == 20
    assert {item["category"] for item in body["items"]} == {"electronics"}


def test_breakdown_carries_everything_the_screen_shows(client: TestClient, dataset: SyntheticDataset) -> None:
    pid = product_id(client, dataset.barcodes["voltix-sound-buds"])
    body = client.get(f"/api/v1/products/{pid}/score").json()
    assert_score_payload(body)
    assert body["adapter"] == "electronics"
    assert sum(sub["weight"] for sub in body["subScores"]) == pytest.approx(1.0, abs=1e-3)
    for sub in body["subScores"]:
        assert {"key", "label", "score", "weight", "sources", "sourceCount", "detail"} <= set(sub)
        assert sub["sourceCount"] == len(sub["sources"])
    stats = body["reviewStats"]
    assert stats["excluded"] == body["excludedReviewCount"] == 20
    assert stats["included"] + stats["excluded"] == stats["total"] == body["reviewCount"]
    assert stats["unfilteredRealUserScore"] - stats["realUserScore"] >= 15
    assert {reason["code"] for reason in stats["excludedByReason"]} >= {"near_duplicate_text", "posting_burst"}
    assert all(reason["label"] for reason in stats["excludedByReason"])


def test_alternatives_are_same_category_better_and_sorted(client: TestClient, dataset: SyntheticDataset) -> None:
    """Acceptance criterion 5 (server side)."""
    pid = product_id(client, dataset.barcodes["quillon-s3"])
    current = client.get(f"/api/v1/products/{pid}").json()
    body = client.get(f"/api/v1/products/{pid}/alternatives").json()
    alternatives = body["alternatives"]
    assert 1 <= len(alternatives) <= 3
    scores = [item["score"]["trueScore"] for item in alternatives]
    assert scores == sorted(scores, reverse=True)
    for item in alternatives:
        assert item["product"]["category"] == current["category"]
        assert item["product"]["subcategory"] == current["subcategory"]
        assert item["product"]["id"] != pid
        assert item["scoreDelta"] == item["score"]["trueScore"] - current["score"]["trueScore"] > 0
        assert item["reason"] and item["reasonKey"]
        assert item["product"]["price"] is not None
        assert_score_payload(item["score"])


def test_best_product_has_no_better_options(client: TestClient) -> None:
    phones = client.get("/api/v1/products", params={"q": "smartphones"}).json()["items"]
    best = max(phones, key=lambda item: item["score"]["trueScore"] or -1)
    body = client.get(f"/api/v1/products/{best['id']}/alternatives").json()
    assert body["alternatives"] == []


def test_alternatives_for_an_unscored_product_have_no_delta(client: TestClient, dataset: SyntheticDataset) -> None:
    pid = product_id(client, dataset.barcodes["ancient-grain-granola"])
    body = client.get(f"/api/v1/products/{pid}/alternatives").json()
    assert body["currentScore"] is None
    assert len(body["alternatives"]) == 3
    assert all(item["scoreDelta"] is None for item in body["alternatives"])
    assert all(item["product"]["subcategory"] == "Breakfast cereal" for item in body["alternatives"])


def test_reviews_endpoint_lists_verdicts(client: TestClient, dataset: SyntheticDataset) -> None:
    pid = product_id(client, dataset.barcodes["kestrin-phone-x"])
    body = client.get(f"/api/v1/products/{pid}/reviews", params={"excludedOnly": "true"}).json()
    assert len(body["items"]) == 10
    for item in body["items"]:
        assert item["excluded"] and item["rating"] == 1
        assert item["authenticityWeight"] < body["exclusionThreshold"]
        assert "Posting burst" in {reason["label"] for reason in item["reasons"]}


def test_methodology_mirrors_the_weights_file(client: TestClient) -> None:
    body = client.get("/api/v1/methodology").json()
    raw = yaml.safe_load(DEFAULT_WEIGHTS_PATH.read_text(encoding="utf-8"))
    assert body["methodologyVersion"] == raw["methodology_version"]
    assert [band["label"] for band in body["bands"]] == ["Poor", "Fair", "Good"]
    signals = {signal["code"]: signal for signal in body["authenticity"]["signals"]}
    assert set(signals) == set(raw["authenticity"]["signals"])
    for code, signal in signals.items():
        assert signal["multiplier"] == raw["authenticity"]["signals"][code]["multiplier"]
    adapters = {adapter["key"]: adapter for adapter in body["adapters"]}
    assert set(adapters) == {"food", "food_label", "electronics", "generic"}
    assert adapters["generic"]["isFallback"]
    assert adapters["food_label"]["dataSources"] == ["Open Food Facts", "label photos"]
    assert adapters["food_label"]["usesReviews"] is False
    assert adapters["food"]["usesReviews"] is True
    for adapter in adapters.values():
        assert sum(sub["weight"] for sub in adapter["subScores"]) == pytest.approx(1.0, abs=1e-3)


def test_unknown_product_is_404(client: TestClient) -> None:
    assert client.get("/api/v1/products/99999/score").status_code == 404


def test_editing_weights_yaml_changes_the_served_score(
    seeded_engine: Engine, dataset: SyntheticDataset, tmp_path: Path
) -> None:
    """Acceptance criterion 6, through the running API: no restart, no code edit."""
    weights = tmp_path / "weights.yaml"
    weights.write_text(DEFAULT_WEIGHTS_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    with make_client(seeded_engine, weights) as client:
        pid = product_id(client, dataset.barcodes["sea-salt-kettle-chips"])
        before = client.get(f"/api/v1/products/{pid}/score").json()

        data = yaml.safe_load(weights.read_text(encoding="utf-8"))
        data["adapters"]["food"]["sub_scores"]["nutrient_density"]["weight"] = 0.9
        weights.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        stat = weights.stat()
        os.utime(weights, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

        after = client.get(f"/api/v1/products/{pid}/score").json()
        history = client.get(f"/api/v1/products/{pid}/score/history").json()["entries"]

    assert after["trueScore"] < before["trueScore"]
    assert after["configHash"] != before["configHash"]
    nutrient = next(sub for sub in after["subScores"] if sub["key"] == "nutrient_density")
    assert nutrient["weight"] == pytest.approx(0.9 / 1.7, abs=1e-4)
    assert {entry["configHash"] for entry in history} >= {before["configHash"], after["configHash"]}


def test_invalid_weights_file_is_reported_not_ignored(seeded_engine: Engine, tmp_path: Path) -> None:
    weights = tmp_path / "weights.yaml"
    weights.write_text("methodology_version: broken\n", encoding="utf-8")
    with make_client(seeded_engine, weights) as client:
        response = client.get("/api/v1/methodology")
    assert response.status_code == 503
    assert "invalid" in response.json()["detail"]
