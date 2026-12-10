"""Open Food Facts mapping and client, against API responses saved in tests/fixtures.

The fixtures are real Open Food Facts records (Open Database License); the tests never
touch the network.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from app.barcodes import barcode_variants, normalize_barcode
from app.ingestion.base import LookupUnavailable
from app.ingestion.open_food_facts import (
    EFSA_SOURCE,
    MAPPING_VERSION,
    MAPPING_VERSION_KEY,
    SOURCE_NAME,
    OpenFoodFactsClient,
    OpenFoodFactsLookup,
    additive_tags,
    map_nutrition,
    map_product,
    pretty_tag,
    taxonomy_tags,
)
from app.ingestion.sources import OPEN_FOOD_FACTS
from app.scoring.config import ScoringConfig
from app.scoring.engine import compute_true_score
from app.scoring.types import BrandInput, ProductInput
from tests.factories import BASE_TIME

FIXTURES = Path(__file__).parent / "fixtures" / "open_food_facts"
CHEERIOS = "0016000275287"
LAYS = "0028400090858"
PRINGLES = "0038000138416"
DIET_COKE = "0049000028911"
NUTELLA = "3017620422003"
GUM = "0022000005120"
YOGURT = "0856904000376"
KETCHUP = "0028000648503"


def raw_product(code: str) -> dict[str, Any]:
    data = json.loads((FIXTURES / f"product-{code}.json").read_text(encoding="utf-8"))
    product: dict[str, Any] = data["product"]
    return product


def taxonomy() -> dict[str, Mapping[str, Any]]:
    data: dict[str, Mapping[str, Any]] = json.loads((FIXTURES / "additives.json").read_text(encoding="utf-8"))
    return data


def as_input(code: str) -> ProductInput:
    """A fixture product as the engine sees it after ingestion."""
    source = map_product(code, raw_product(code), taxonomy())
    return ProductInput(
        product_id=code,
        name=source.name,
        category=source.category,
        subcategory=source.subcategory,
        brand=BrandInput(name=source.brand, service_resolution_rate=None, service_response_hours=None, sources=()),
        attributes=source.attributes,
        field_sources=source.field_sources,
        reviews=(),
        updated_at=BASE_TIME,
        data_source=source.data_source,
    )


# --- Mapping ------------------------------------------------------------------------


def test_product_with_no_additives_maps_every_label_field() -> None:
    mapped = map_product(LAYS, raw_product(LAYS), taxonomy())
    assert mapped.barcode == LAYS
    assert mapped.name == "Classic Potato Chips"
    assert mapped.brand == "Lay's"
    assert mapped.category == "food"
    assert mapped.subcategory == "Potato crisps"
    assert mapped.data_source == OPEN_FOOD_FACTS
    assert mapped.price_cents is None
    assert mapped.attributes["additives"] == []
    assert mapped.attributes["nova_group"] == 3
    assert set(mapped.attributes["nutrition_per_100g"]) == {
        "energy_kcal", "protein_g", "fiber_g", "sugars_g", "saturated_fat_g", "sodium_mg",
    }
    assert mapped.field_sources["nova_group"] == (SOURCE_NAME,)


def test_group_code_is_dropped_and_its_rating_inherited() -> None:
    product = raw_product(CHEERIOS)
    assert {"en:e340", "en:e340iii"} <= set(product["additives_tags"])
    assert additive_tags(product) == ["en:e340iii"]
    mapped = map_product(CHEERIOS, product, taxonomy())
    assert mapped.attributes["additives"] == [{"code": "E340iii", "name": "Tripotassium phosphate", "risk": "high"}]
    assert mapped.field_sources["additives"] == (SOURCE_NAME, EFSA_SOURCE)


def test_additive_without_an_efsa_rating_is_recorded_as_unrated() -> None:
    mapped = map_product(NUTELLA, raw_product(NUTELLA), taxonomy())
    assert mapped.attributes["additives"] == [{"code": "E322", "name": "Lecithins", "risk": "unrated"}]
    assert mapped.brand == "Ferrero"


def test_parts_of_a_zero_total_are_zero() -> None:
    """Diet Coke lists 0 g fat and 0 g carbohydrate but leaves saturated fat, sugars and
    fibre blank; those cannot be anything but 0."""
    attributes = map_product(DIET_COKE, raw_product(DIET_COKE), taxonomy()).attributes
    nutrition = attributes["nutrition_per_100g"]
    assert nutrition["saturated_fat_g"] == 0
    assert nutrition["sugars_g"] == 0
    assert nutrition["fiber_g"] == 0
    assert nutrition["sodium_mg"] == pytest.approx(11.3, abs=0.01)
    assert attributes["nutrition_zero_because"] == {
        "saturated_fat_g": "total fat is 0 g",
        "sugars_g": "total carbohydrate is 0 g",
        "fiber_g": "total carbohydrate is 0 g",
    }


def test_blank_nutrients_with_unknown_totals_are_left_out() -> None:
    """The gum's record has only calories: nothing can be inferred."""
    attributes = map_product(GUM, raw_product(GUM), taxonomy()).attributes
    assert set(attributes["nutrition_per_100g"]) == {"energy_kcal"}
    assert "nutrition_zero_because" not in attributes


def test_english_ingredient_list_is_kept_for_classification() -> None:
    attributes = map_product(YOGURT, raw_product(YOGURT), taxonomy()).attributes
    assert "nova_group" not in attributes
    assert attributes["ingredients_text"].startswith("Grade A Pasteurized Organic Cultured Whole Milk")
    other_language = {**raw_product(YOGURT), "lang": "fr", "ingredients_text_en": ""}
    assert "ingredients_text" not in map_product(YOGURT, other_language, taxonomy()).attributes


def test_missing_nova_group_is_left_out() -> None:
    assert "nova_group" not in map_product(CHEERIOS, raw_product(CHEERIOS), taxonomy()).attributes


def test_additives_are_unknown_without_an_ingredient_list() -> None:
    product = {**raw_product(LAYS), "ingredients_n": 0, "ingredients_text": "", "additives_tags": []}
    mapped = map_product(LAYS, product, taxonomy())
    assert "additives" not in mapped.attributes
    assert "additives" not in mapped.field_sources


def test_unit_conversions_fill_only_blank_values() -> None:
    assert map_nutrition({"energy-kj_100g": 418.4, "salt_100g": 1.25}) == {"energy_kcal": 100.0, "sodium_mg": 500.0}
    assert map_nutrition({"energy-kcal_100g": 90, "energy-kj_100g": 418.4, "sodium_100g": 0.2, "salt_100g": 9}) == {
        "energy_kcal": 90.0,
        "sodium_mg": 200.0,
    }
    assert map_nutrition({"proteins_100g": "7.5", "fiber_100g": "n/a", "sugars_100g": -1}) == {"protein_g": 7.5}
    assert map_nutrition(None) == {}


@pytest.mark.parametrize(("value", "expected"), [(4, 4), ("2", 2), (0, None), (5, None), (2.5, None), (None, None)])
def test_nova_group_must_be_one_to_four(value: Any, expected: int | None) -> None:
    mapped = map_product(LAYS, {**raw_product(LAYS), "nova_group": value}, taxonomy())
    assert mapped.attributes.get("nova_group") == expected


def test_names_and_categories_fall_back_sensibly() -> None:
    assert pretty_tag("en:breakfast-cereals") == "Breakfast cereals"
    bare = map_product("12345678", {"code": "12345678"}, {})
    assert bare.name == "Unnamed product 12345678"
    assert bare.brand == "Unknown brand"
    assert bare.subcategory == "Packaged food"
    assert bare.attributes == {MAPPING_VERSION_KEY: MAPPING_VERSION}
    tabbed = map_product(GUM, raw_product(GUM), taxonomy())
    assert "\t" not in tabbed.name
    by_hierarchy = map_product("12345678", {"categories_hierarchy": ["en:snacks", "en:salty-snacks"]}, {})
    assert by_hierarchy.subcategory == "Salty snacks"


def test_taxonomy_lookup_includes_group_codes() -> None:
    assert taxonomy_tags(["en:e340iii", "en:e330", "en:e150a"]) == [
        "en:e340iii", "en:e340", "en:e330", "en:e150a", "en:e150",
    ]


def test_barcode_forms() -> None:
    assert normalize_barcode(" 0028400090858 ") == "0028400090858"
    assert normalize_barcode("abc") is None
    assert normalize_barcode("1234567") is None
    assert barcode_variants("028400090858") == ("028400090858", "0028400090858")
    assert barcode_variants("0028400090858") == ("0028400090858", "028400090858")
    assert barcode_variants("3017620422003") == ("3017620422003",)


# --- Label-only scores of real products ---------------------------------------------


def test_real_products_get_label_only_scores(config: ScoringConfig) -> None:
    lays = compute_true_score(as_input(LAYS), config)
    assert lays.adapter == "food_label"
    assert lays.status == "scored"
    assert lays.review_stats.total == 0
    subs = {sub.key: sub.score for sub in lays.sub_scores}
    assert subs["additive_risk"] == 100
    assert subs["processing_level"] == 55
    # +35 from protein and fibre, -65 from sugars, saturated fat, sodium and energy.
    assert subs["nutrient_density"] == pytest.approx(20.2, abs=0.1)
    assert lays.true_score == 59
    assert {source.name for source in lays.sources} == {SOURCE_NAME}

    pringles = compute_true_score(as_input(PRINGLES), config)
    assert pringles.status == "scored"
    additive = next(sub for sub in pringles.sub_scores if sub.key == "additive_risk")
    assert additive.score == 95
    assert "no EFSA rating" in additive.detail
    assert pringles.true_score is not None and pringles.true_score < lays.true_score

    assert compute_true_score(as_input(NUTELLA), config).status == "scored"


def test_label_rules_turn_gaps_into_scores_without_estimating(config: ScoringConfig) -> None:
    coke = compute_true_score(as_input(DIET_COKE), config)
    assert coke.status == "scored"
    density = next(sub for sub in coke.sub_scores if sub.key == "nutrient_density")
    assert "Saturated fat counted as 0 because total fat is 0 g." in density.detail

    cheerios = compute_true_score(as_input(CHEERIOS), config)
    assert cheerios.status == "scored"
    processing = next(sub for sub in cheerios.sub_scores if sub.key == "processing_level")
    # Oats, corn starch, sugar, salt, a phosphate: culinary additions, no ultra-processing markers.
    assert processing.detail == (
        "NOVA group 3 of 4, assigned by TrueScore from the ingredient list (starch, sugar, salt, E340iii)."
    )

    yogurt = compute_true_score(as_input(YOGURT), config)
    assert yogurt.status == "scored"
    processing = next(sub for sub in yogurt.sub_scores if sub.key == "processing_level")
    assert processing.detail.startswith("NOVA group 1 of 4")


def test_real_products_with_real_gaps_stay_insufficient(config: ScoringConfig) -> None:
    gum = compute_true_score(as_input(GUM), config)
    assert gum.true_score is None
    assert set(gum.missing_fields) == {
        "nutrition_per_100g.sugars_g", "nutrition_per_100g.saturated_fat_g", "nutrition_per_100g.sodium_mg",
    }

    ketchup = compute_true_score(as_input(KETCHUP), config)
    assert ketchup.true_score is None
    assert ketchup.missing_fields == ("additives", "nova_group")


# --- Client -------------------------------------------------------------------------


class FakeFetch:
    """Serves saved responses by URL and records what was asked."""

    def __init__(self, responses: Mapping[str, tuple[int, bytes]]) -> None:
        self.responses = responses
        self.urls: list[str] = []
        self.headers: list[Mapping[str, str]] = []

    def __call__(self, url: str, headers: Mapping[str, str], timeout: float) -> tuple[int, bytes]:
        self.urls.append(url)
        self.headers.append(headers)
        for fragment, response in self.responses.items():
            if fragment in url:
                return response
        return 404, b'{"status": 0}'


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def test_client_reads_a_product_and_its_additive_ratings() -> None:
    fetch = FakeFetch({
        f"/product/{CHEERIOS}.json": (200, fixture_bytes(f"product-{CHEERIOS}.json")),
        "/taxonomy?": (200, fixture_bytes("additives.json")),
    })
    client = OpenFoodFactsClient(base_url="https://off.test/", user_agent="TrueScore-test", fetch=fetch)
    source = OpenFoodFactsLookup(client).find(CHEERIOS)
    assert source is not None
    [product] = list(source.products())
    assert product.attributes["additives"][0]["risk"] == "high"
    assert [brand.has_service_record for brand in source.brands()] == [False]
    assert list(source.reviews()) == []
    product_url, taxonomy_url = fetch.urls
    assert product_url.startswith(f"https://off.test/api/v2/product/{CHEERIOS}.json?fields=code,")
    assert "tagtype=additives" in taxonomy_url
    assert "tags=en:e340iii,en:e340" in taxonomy_url
    assert fetch.headers[0]["User-Agent"] == "TrueScore-test"


@pytest.mark.parametrize("response", [(404, b'{"status": 0}'), (200, b'{"status": 0, "status_verbose": "product not found"}')])
def test_client_reports_an_unknown_barcode_as_none(response: tuple[int, bytes]) -> None:
    client = OpenFoodFactsClient(fetch=FakeFetch({"/product/": response}))
    assert OpenFoodFactsLookup(client).find("0000000000000") is None


@pytest.mark.parametrize("response", [(503, b"busy"), (429, b"slow down"), (200, b"<html>not json</html>")])
def test_client_errors_are_unavailable_not_empty(response: tuple[int, bytes]) -> None:
    client = OpenFoodFactsClient(fetch=FakeFetch({"/product/": response}))
    with pytest.raises(LookupUnavailable):
        OpenFoodFactsLookup(client).find(LAYS)


def test_no_taxonomy_request_without_additives() -> None:
    fetch = FakeFetch({f"/product/{LAYS}.json": (200, fixture_bytes(f"product-{LAYS}.json"))})
    source = OpenFoodFactsLookup(OpenFoodFactsClient(fetch=fetch)).find(LAYS)
    assert source is not None
    assert len(fetch.urls) == 1
