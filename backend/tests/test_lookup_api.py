"""Scanning a real product: barcode miss -> Open Food Facts -> stored -> label-only score.

Uses its own seeded database (products fetched here must not leak into the other API
tests) and a fake lookup serving saved Open Food Facts responses; no network.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db import make_engine
from app.ingestion.base import LookupUnavailable
from app.ingestion.label_photo import LabelImage, LabelReaderUnavailable, LabelReadError, LabelReading
from app.ingestion.open_food_facts import MAPPING_VERSION, MAPPING_VERSION_KEY, OpenFoodFactsSource, map_product
from app.main import create_app
from app.models import Brand, Product
from app.scoring.config import DEFAULT_WEIGHTS_PATH, ScoringConfig
from app.seed.seed_data import SyntheticDataset, seed_database
from app.services.lookup import fetch_and_store
from app.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures" / "open_food_facts"
CHEERIOS = "0016000275287"
KETCHUP = "0028000648503"
LAYS = "0028400090858"
PRINGLES = "0038000138416"
NUTELLA = "3017620422003"
MISSING = "0000000000000"
BROKEN = "0000000000017"


class FakeLookup:
    """Serves fixture products; counts calls; can be told to fail or to rewrite a
    product (to put it in a chosen subcategory or brand)."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.overrides: dict[str, dict[str, Any]] = {}
        self.taxonomy = json.loads((FIXTURES / "additives.json").read_text(encoding="utf-8"))

    def find(self, barcode: str) -> OpenFoodFactsSource | None:
        self.calls.append(barcode)
        if barcode == BROKEN:
            raise LookupUnavailable("Open Food Facts answered HTTP 503")
        path = FIXTURES / f"product-{barcode}.json"
        if not path.exists():
            return None
        product = json.loads(path.read_text(encoding="utf-8"))["product"]
        mapped = map_product(barcode, product, self.taxonomy)
        if barcode in self.overrides:
            mapped = replace(mapped, **self.overrides[barcode])
        return OpenFoodFactsSource(mapped)


@pytest.fixture(scope="module")
def engine(dataset: SyntheticDataset, config: ScoringConfig) -> Iterator[Engine]:
    db = make_engine("sqlite://")
    seed_database(db, config, dataset=dataset)
    yield db
    db.dispose()


@pytest.fixture(scope="module")
def lookup() -> FakeLookup:
    return FakeLookup()


@pytest.fixture(scope="module")
def client(engine: Engine, lookup: FakeLookup) -> Iterator[TestClient]:
    settings = Settings(database_url="sqlite://", weights_path=DEFAULT_WEIGHTS_PATH, cors_origins=("*",))
    with TestClient(create_app(settings, engine=engine, product_lookup=lookup)) as test_client:
        yield test_client


def test_unknown_barcode_is_fetched_stored_and_scored_label_only(client: TestClient, lookup: FakeLookup) -> None:
    response = client.get(f"/api/v1/products/barcode/{LAYS}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["name"] == "Classic Potato Chips"
    assert body["dataSource"] == "open_food_facts"
    assert body["dataSourceLabel"] == "Open Food Facts"
    assert body["sourceUrl"] == f"https://world.openfoodfacts.org/product/{LAYS}"
    assert body["price"] is None
    score = body["score"]
    assert score["adapter"] == "food_label"
    assert score["adapterLabel"] == "Food (label only)"
    assert score["usesReviews"] is False
    assert score["status"] == "scored"
    assert score["trueScore"] == 59
    assert score["reviewCount"] == 0
    assert score["excludedReviewCount"] == 0
    assert [source["name"] for source in score["sources"]] == ["Open Food Facts"]
    assert lookup.calls == [LAYS]

    breakdown = client.get(f"/api/v1/products/{body['id']}/score").json()
    assert [sub["key"] for sub in breakdown["subScores"]] == ["additive_risk", "processing_level", "nutrient_density"]
    assert breakdown["usesReviews"] is False


def test_second_scan_is_served_from_the_database(client: TestClient, lookup: FakeLookup) -> None:
    first = client.get(f"/api/v1/products/barcode/{LAYS}").json()
    calls = len(lookup.calls)
    again = client.get(f"/api/v1/products/barcode/{LAYS}").json()
    upc_a = client.get(f"/api/v1/products/barcode/{LAYS[1:]}").json()
    assert again["id"] == first["id"] == upc_a["id"]
    assert len(lookup.calls) == calls


def test_real_product_with_a_gap_is_insufficient(client: TestClient) -> None:
    # Open Food Facts has this ketchup's nutrients but no ingredient list.
    score = client.get(f"/api/v1/products/barcode/{KETCHUP}").json()["score"]
    assert score["status"] == "insufficient_data"
    assert score["trueScore"] is None
    assert score["missingFields"] == ["additives", "nova_group"]
    assert score["verdict"] == "Insufficient data: missing additives, nova_group."


def test_barcode_nobody_has_is_404_with_a_clear_message(client: TestClient) -> None:
    response = client.get(f"/api/v1/products/barcode/{MISSING}")
    assert response.status_code == 404
    assert response.json()["detail"] == f"Barcode {MISSING} isn't in TrueScore or Open Food Facts yet."


def test_source_outage_is_502_not_404(client: TestClient) -> None:
    response = client.get(f"/api/v1/products/barcode/{BROKEN}")
    assert response.status_code == 502
    assert "Couldn't reach Open Food Facts" in response.json()["detail"]


def test_text_that_is_not_a_barcode_never_reaches_the_source(client: TestClient, lookup: FakeLookup) -> None:
    calls = len(lookup.calls)
    assert client.get("/api/v1/products/barcode/not-a-code").status_code == 404
    assert len(lookup.calls) == calls


def test_without_a_lookup_unknown_barcodes_are_plain_404(engine: Engine) -> None:
    settings = Settings(database_url="sqlite://", weights_path=DEFAULT_WEIGHTS_PATH, cors_origins=("*",))
    with TestClient(create_app(settings, engine=engine)) as plain:
        response = plain.get(f"/api/v1/products/barcode/{PRINGLES}9")
    assert response.status_code == 404
    assert response.json()["detail"] == f"No product with barcode {PRINGLES}9."


def test_better_options_never_mix_scoring_methods(
    client: TestClient, lookup: FakeLookup, dataset: SyntheticDataset, engine: Engine
) -> None:
    seeded = client.get(f"/api/v1/products/barcode/{dataset.barcodes['sea-salt-kettle-chips']}").json()
    subcategory = seeded["subcategory"]
    lookup.overrides[PRINGLES] = {"subcategory": subcategory}
    pringles = client.get(f"/api/v1/products/barcode/{PRINGLES}").json()
    assert pringles["score"]["trueScore"] == 44
    # Lay's (59, label only) was stored earlier under its own subcategory; put it next
    # to the seeded chips too, by re-fetching it with the override.
    lookup.overrides[LAYS] = {"subcategory": subcategory}
    with Session(engine) as session:
        fetch_and_store(session, lookup, LAYS)
        session.commit()

    for_pringles = client.get(f"/api/v1/products/{pringles['id']}/alternatives").json()
    assert [item["product"]["name"] for item in for_pringles["alternatives"]] == ["Classic Potato Chips"]
    assert all(item["score"]["adapter"] == "food_label" for item in for_pringles["alternatives"])

    for_seeded = client.get(f"/api/v1/products/{seeded['id']}/alternatives").json()
    assert all(item["product"]["dataSource"] == "demo" for item in for_seeded["alternatives"])
    assert all(item["score"]["adapter"] == "food" for item in for_seeded["alternatives"])


def test_fetched_product_never_blanks_an_existing_brand(
    client: TestClient, lookup: FakeLookup, engine: Engine
) -> None:
    with Session(engine) as session:
        brand = session.scalars(select(Brand).where(Brand.service_resolution_rate.is_not(None))).first()
        assert brand is not None
        name, rate = brand.name, brand.service_resolution_rate
    lookup.overrides[CHEERIOS] = {"brand": name}
    with Session(engine) as session:
        fetch_and_store(session, lookup, CHEERIOS)
        session.commit()
    with Session(engine) as session:
        stored = session.scalars(select(Brand).where(Brand.name == name)).one()
        assert stored.service_resolution_rate == rate


# --- Label photos -------------------------------------------------------------------------

JPEG_B64 = base64.b64encode(b"\xff\xd8\xff\xe0label-photo").decode()
PHOTO = {"mediaType": "image/jpeg", "data": JPEG_B64}


def ketchup_reading(**changes: Any) -> LabelReading:
    base: dict[str, Any] = {
        "is_food_label": True,
        "product_name": "Tomato Ketchup",
        "brand": "Maggi",
        "product_type": "tomato ketchup",
        "nutrition_basis": "per_serving",
        "serving_size_g": 17,
        "energy_kcal": 20,
        "fat_g": 0,
        "saturated_fat_g": None,
        "carbohydrate_g": 5,
        "sugars_g": 4,
        "fiber_g": None,
        "protein_g": 0,
        "sodium_mg": 120,
        "ingredients_text": "Tomato concentrate, sugar, distilled vinegar, salt, onion powder, spice",
        "additive_codes": [],
        "problems": None,
    }
    base.update(changes)
    return LabelReading.model_validate(base)


class FakeReader:
    def __init__(self) -> None:
        self.result: LabelReading | Exception = ketchup_reading()
        self.images: list[int] = []

    def read(self, images: Sequence[LabelImage]) -> LabelReading:
        self.images.append(len(images))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class FakeRatings:
    def __init__(self) -> None:
        self.taxonomy: dict[str, Any] = json.loads((FIXTURES / "additives.json").read_text(encoding="utf-8"))

    def additive_taxonomy(self, tags: Sequence[str]) -> dict[str, Mapping[str, Any]]:
        return {tag: self.taxonomy[tag] for tag in tags if tag in self.taxonomy}


@pytest.fixture(scope="module")
def reader() -> FakeReader:
    return FakeReader()


@pytest.fixture(scope="module")
def photo_client(engine: Engine, lookup: FakeLookup, reader: FakeReader) -> Iterator[TestClient]:
    settings = Settings(database_url="sqlite://", weights_path=DEFAULT_WEIGHTS_PATH, cors_origins=("*",))
    app = create_app(settings, engine=engine, product_lookup=lookup, label_reader=reader, additive_ratings=FakeRatings())
    with TestClient(app) as test_client:
        yield test_client


def test_features_say_what_the_server_can_do(client: TestClient, photo_client: TestClient) -> None:
    assert client.get("/api/v1/features").json() == {"productLookup": True, "labelReader": False}
    assert photo_client.get("/api/v1/features").json() == {"productLookup": True, "labelReader": True}


def test_label_photo_fills_the_gaps_of_a_known_product(
    photo_client: TestClient, reader: FakeReader, lookup: FakeLookup
) -> None:
    reader.result = ketchup_reading()
    before = photo_client.get(f"/api/v1/products/barcode/{KETCHUP}").json()
    assert before["score"]["status"] == "insufficient_data"

    response = photo_client.post(f"/api/v1/products/barcode/{KETCHUP}/label", json={"images": [PHOTO, PHOTO]})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == before["id"]
    assert body["dataSource"] == "open_food_facts"
    assert body["score"]["status"] == "scored"
    assert body["score"]["adapter"] == "food_label"
    assert reader.images[-1] == 2

    breakdown = photo_client.get(f"/api/v1/products/{body['id']}/score").json()
    subs = {sub["key"]: sub for sub in breakdown["subScores"]}
    assert subs["additive_risk"]["sources"] == ["Label photo (read by Claude)"]
    assert subs["processing_level"]["detail"].startswith("NOVA group 3 of 4, assigned by TrueScore")
    assert "No fiber listed" in subs["nutrient_density"]["detail"]
    assert "Saturated fat counted as 0 because total fat is 0 g." in subs["nutrient_density"]["detail"]

    # Photo data is never overwritten by a later Open Food Facts refresh.
    calls = len(lookup.calls)
    again = photo_client.get(f"/api/v1/products/barcode/{KETCHUP}").json()
    assert again["score"]["status"] == "scored"
    assert len(lookup.calls) == calls


def test_label_photo_creates_a_product_no_source_has(photo_client: TestClient, reader: FakeReader) -> None:
    reader.result = ketchup_reading(product_name="Garden Salsa", brand="Local Farm", product_type="salsa")
    response = photo_client.post("/api/v1/products/barcode/0000000000024/label", json={"images": [PHOTO]})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["name"] == "Garden Salsa"
    assert body["subcategory"] == "Salsa"
    assert body["dataSource"] == "label_photo"
    assert body["dataSourceLabel"] == "label photos"
    assert body["sourceUrl"] is None
    assert body["score"]["status"] == "scored"


@pytest.mark.parametrize(
    ("result", "status", "detail"),
    [
        (ketchup_reading(is_food_label=False), 422, "doesn't look like a food label"),
        (ketchup_reading(nutrition_basis="not_visible", ingredients_text=None), 422, "Couldn't read the nutrition panel"),
        (LabelReadError("Claude declined to read these photos."), 422, "declined"),
        (LabelReaderUnavailable("could not reach Claude"), 503, "Couldn't read the label: could not reach Claude."),
    ],
)
def test_label_photo_failures_explain_themselves(
    photo_client: TestClient, reader: FakeReader, result: LabelReading | Exception, status: int, detail: str
) -> None:
    reader.result = result
    response = photo_client.post(f"/api/v1/products/barcode/{CHEERIOS}/label", json={"images": [PHOTO]})
    assert response.status_code == status
    assert detail in response.json()["detail"]


def test_label_photo_requests_are_checked(client: TestClient, photo_client: TestClient) -> None:
    assert client.post(f"/api/v1/products/barcode/{CHEERIOS}/label", json={"images": [PHOTO]}).status_code == 503
    bad_type = photo_client.post(
        f"/api/v1/products/barcode/{CHEERIOS}/label", json={"images": [{"mediaType": "image/heic", "data": JPEG_B64}]}
    )
    assert bad_type.status_code == 422
    assert "JPEG, PNG, WebP or GIF" in bad_type.json()["detail"]
    assert photo_client.post("/api/v1/products/barcode/abc/label", json={"images": [PHOTO]}).status_code == 422
    assert photo_client.post(f"/api/v1/products/barcode/{CHEERIOS}/label", json={"images": []}).status_code == 422
    assert photo_client.post(f"/api/v1/products/barcode/{CHEERIOS}/label", json={"images": [PHOTO] * 4}).status_code == 422


def test_products_mapped_by_an_older_version_are_fetched_again(
    client: TestClient, lookup: FakeLookup, engine: Engine
) -> None:
    client.get(f"/api/v1/products/barcode/{NUTELLA}")
    with Session(engine) as session:
        product = session.scalars(select(Product).where(Product.barcode == NUTELLA)).one()
        product.attributes = {**product.attributes, MAPPING_VERSION_KEY: MAPPING_VERSION - 1}
        session.commit()
    calls = len(lookup.calls)
    client.get(f"/api/v1/products/barcode/{NUTELLA}")
    assert len(lookup.calls) == calls + 1
    with Session(engine) as session:
        product = session.scalars(select(Product).where(Product.barcode == NUTELLA)).one()
        assert product.attributes[MAPPING_VERSION_KEY] == MAPPING_VERSION
    client.get(f"/api/v1/products/barcode/{NUTELLA}")
    assert len(lookup.calls) == calls + 1


def test_the_refreshing_request_itself_returns_the_new_data(
    client: TestClient, lookup: FakeLookup, engine: Engine
) -> None:
    first = client.get(f"/api/v1/products/barcode/{CHEERIOS}").json()
    assert first["score"]["status"] == "scored"
    with Session(engine) as session:
        product = session.scalars(select(Product).where(Product.barcode == CHEERIOS)).one()
        stale = {key: value for key, value in product.attributes.items() if key not in ("ingredients_text", "nova_group")}
        product.attributes = {**stale, MAPPING_VERSION_KEY: MAPPING_VERSION - 1}
        session.commit()
    stale_score = client.get(f"/api/v1/products/{first['id']}").json()["score"]
    assert stale_score["status"] == "insufficient_data"

    refreshed = client.get(f"/api/v1/products/barcode/{CHEERIOS}").json()
    assert refreshed["attributes"][MAPPING_VERSION_KEY] == MAPPING_VERSION
    assert refreshed["score"]["status"] == "scored"
