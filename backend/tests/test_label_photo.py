"""Label photos: decoding, conversion to per-100 g, merging, and the Claude reader.

The reader is tested against a fake client; no request reaches the API.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import anthropic
import httpx2
import pytest

from app.ingestion.label_photo import (
    LABEL_PHOTO_KEY,
    PHOTO_SOURCE,
    READING_SCHEMA,
    ClaudeLabelReader,
    ExistingProduct,
    LabelImage,
    LabelReaderUnavailable,
    LabelReadError,
    LabelReading,
    additive_tags_from_codes,
    decode_image,
    label_nutrition,
    merge_label_photo,
    parse_effort,
    rating_tags,
    usable,
)
from app.ingestion.sources import LABEL_PHOTO, OPEN_FOOD_FACTS

FIXTURES = Path(__file__).parent / "fixtures" / "open_food_facts"
JPEG = b"\xff\xd8\xff\xe0fake-jpeg-bytes"


def reading(**changes: Any) -> LabelReading:
    """A ketchup label read per serving (17 g), the way the US panel prints it."""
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


def taxonomy() -> dict[str, Mapping[str, Any]]:
    data: dict[str, Mapping[str, Any]] = json.loads((FIXTURES / "additives.json").read_text(encoding="utf-8"))
    return data


# --- Decoding -------------------------------------------------------------------------


def test_images_are_checked_before_anything_is_sent() -> None:
    image = decode_image("image/jpeg", base64.b64encode(JPEG).decode())
    assert image == LabelImage(media_type="image/jpeg", data=JPEG)
    with pytest.raises(LabelReadError, match="JPEG, PNG, WebP or GIF"):
        decode_image("image/heic", base64.b64encode(JPEG).decode())
    with pytest.raises(LabelReadError, match="damaged"):
        decode_image("image/jpeg", "not base64!")
    with pytest.raises(LabelReadError, match="empty"):
        decode_image("image/png", "")
    with pytest.raises(LabelReadError, match="larger than 5 MB"):
        decode_image("image/jpeg", base64.b64encode(b"x" * 5_000_001).decode())


def test_effort_setting_is_validated() -> None:
    assert parse_effort(" Low ") == "low"
    with pytest.raises(ValueError, match="one of low, medium"):
        parse_effort("turbo")


def test_schema_matches_the_reading_model() -> None:
    assert set(READING_SCHEMA["properties"]) == set(LabelReading.model_fields)
    assert READING_SCHEMA["required"] == list(LabelReading.model_fields)
    assert READING_SCHEMA["additionalProperties"] is False


# --- Conversion -------------------------------------------------------------------------


def test_per_serving_values_become_per_100g_and_zero_totals_fill_parts() -> None:
    nutrition, zeroed = label_nutrition(reading())
    factor = 100 / 17
    assert nutrition["energy_kcal"] == pytest.approx(20 * factor, abs=0.001)
    assert nutrition["sugars_g"] == pytest.approx(4 * factor, abs=0.001)
    assert nutrition["sodium_mg"] == pytest.approx(120 * factor, abs=0.001)
    assert nutrition["protein_g"] == 0
    # Fat is 0 g, so saturated fat is 0 g; carbohydrate is 5 g, so fibre stays unknown.
    assert nutrition["saturated_fat_g"] == 0
    assert "fiber_g" not in nutrition
    assert zeroed == {"saturated_fat_g": "total fat is 0 g"}


def test_per_100g_values_are_kept_and_unknown_serving_gives_nothing() -> None:
    nutrition, _ = label_nutrition(reading(nutrition_basis="per_100g", energy_kcal=118))
    assert nutrition["energy_kcal"] == 118
    assert label_nutrition(reading(serving_size_g=None)) == ({}, {})
    assert label_nutrition(reading(nutrition_basis="not_visible")) == ({}, {})


def test_only_well_formed_e_numbers_are_looked_up() -> None:
    assert additive_tags_from_codes(["E330", "e150a", "E330", "citric acid", "E12"]) == ["en:e330", "en:e150a"]
    assert rating_tags(reading(additive_codes=["E340iii"])) == ["en:e340iii", "en:e340"]


def test_a_reading_needs_nutrients_or_ingredients() -> None:
    assert usable(reading())
    assert usable(reading(nutrition_basis="not_visible"))
    assert not usable(reading(nutrition_basis="not_visible", ingredients_text="  "))


# --- Merging ----------------------------------------------------------------------------

READ_AT = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def off_ketchup() -> ExistingProduct:
    return ExistingProduct(
        name="Tomato Ketchup Sauce",
        brand="Maggi",
        category="food",
        subcategory="Packaged food",
        price_cents=None,
        currency="USD",
        description="",
        attributes={
            "open_food_facts_mapping": 2,
            "nova_group": 3,
            "nutrition_per_100g": {"energy_kcal": 117.6, "sugars_g": 23.5},
            "nutrition_zero_because": {"saturated_fat_g": "total fat is 0 g"},
        },
        field_sources={"nova_group": ("Open Food Facts",), "nutrition_per_100g": ("Open Food Facts",)},
        data_source=OPEN_FOOD_FACTS,
    )


def test_photo_fields_override_and_the_rest_is_kept() -> None:
    merged = merge_label_photo(
        "0028000648503", off_ketchup(), reading(additive_codes=["E330"]), taxonomy(), READ_AT
    )
    assert merged.data_source == OPEN_FOOD_FACTS
    assert merged.name == "Tomato Ketchup Sauce"
    # Open Food Facts' subcategory was a placeholder; the photo's product type fills it.
    assert merged.subcategory == "Tomato ketchup"
    attributes = merged.attributes
    assert attributes["nova_group"] == 3
    assert attributes["ingredients_text"].startswith("Tomato concentrate")
    assert attributes["additives"] == [{"code": "E330", "name": "Citric acid", "risk": "unrated"}]
    assert attributes["nutrition_per_100g"]["energy_kcal"] == pytest.approx(117.647, abs=0.001)
    assert attributes["nutrition_zero_because"] == {"saturated_fat_g": "total fat is 0 g"}
    assert attributes[LABEL_PHOTO_KEY] == {
        "read_at": READ_AT.isoformat(),
        "fields": ["additives", "ingredients_text", "nutrition_per_100g"],
    }
    assert merged.field_sources["nutrition_per_100g"] == (PHOTO_SOURCE,)
    assert merged.field_sources["nova_group"] == ("Open Food Facts",)


def test_photo_without_a_nutrition_panel_keeps_stored_nutrients() -> None:
    merged = merge_label_photo(
        "0028000648503", off_ketchup(), reading(nutrition_basis="not_visible"), taxonomy(), READ_AT
    )
    assert merged.attributes["nutrition_per_100g"] == {"energy_kcal": 117.6, "sugars_g": 23.5}
    assert merged.attributes["nutrition_zero_because"] == {"saturated_fat_g": "total fat is 0 g"}
    assert merged.attributes[LABEL_PHOTO_KEY]["fields"] == ["additives", "ingredients_text"]


def test_a_product_no_source_has_is_created_from_the_photo() -> None:
    merged = merge_label_photo("0681131000001", None, reading(), taxonomy(), READ_AT)
    assert merged.data_source == LABEL_PHOTO
    assert merged.name == "Tomato Ketchup"
    assert merged.brand == "Maggi"
    assert merged.category == "food"
    unnamed = merge_label_photo("0681131000001", None, reading(product_name=None, brand=None, product_type=None), {}, READ_AT)
    assert unnamed.name == "Unnamed product 0681131000001"
    assert unnamed.brand == "Unknown brand"
    assert unnamed.subcategory == "Packaged food"


# --- Claude reader ------------------------------------------------------------------------


class FakeMessages:
    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


def fake_client(messages: FakeMessages) -> anthropic.Anthropic:
    return cast(anthropic.Anthropic, SimpleNamespace(beta=SimpleNamespace(messages=messages)))


def reply(text: str, stop_reason: str = "end_turn") -> Any:
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
    )


def test_reader_sends_the_photos_and_parses_the_structured_reply() -> None:
    messages = FakeMessages(reply(reading().model_dump_json()))
    reader = ClaudeLabelReader(fake_client(messages), "claude-opus-5-5", "low")
    result = reader.read([LabelImage("image/jpeg", JPEG), LabelImage("image/png", b"png")])
    assert result == reading()
    [call] = messages.calls
    assert call["model"] == "claude-opus-5-5"
    assert call["fallbacks"] == "default"
    assert call["betas"] == ["server-side-fallback-2026-07-01"]
    assert call["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": READING_SCHEMA}}
    images = [block for block in call["messages"][0]["content"] if block["type"] == "image"]
    assert [image["source"]["media_type"] for image in images] == ["image/jpeg", "image/png"]
    assert base64.b64decode(images[0]["source"]["data"]) == JPEG
    assert "guessed number would mislead" in call["system"]


def test_reader_reports_a_refusal_to_the_user() -> None:
    reader = ClaudeLabelReader(fake_client(FakeMessages(reply("", "refusal"))), "claude-opus-5-5", "low")
    with pytest.raises(LabelReadError, match="declined"):
        reader.read([LabelImage("image/jpeg", JPEG)])


def test_reader_treats_a_cut_off_reply_as_unavailable() -> None:
    reader = ClaudeLabelReader(fake_client(FakeMessages(reply("{", "max_tokens"))), "claude-opus-5-5", "low")
    with pytest.raises(LabelReaderUnavailable, match="cut off"):
        reader.read([LabelImage("image/jpeg", JPEG)])


REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


@pytest.mark.parametrize(
    ("error", "kind", "message"),
    [
        (anthropic.AuthenticationError("bad key", response=httpx2.Response(401, request=REQUEST), body=None), LabelReaderUnavailable, "credentials were refused"),
        (anthropic.RateLimitError("slow", response=httpx2.Response(429, request=REQUEST), body=None), LabelReaderUnavailable, "rate limited"),
        (
            anthropic.BadRequestError(
                "Your credit balance is too low to access the Anthropic API.",
                response=httpx2.Response(400, request=REQUEST),
                body=None,
            ),
            LabelReaderUnavailable,
            "no API credits left",
        ),
        (anthropic.BadRequestError("invalid schema", response=httpx2.Response(400, request=REQUEST), body=None), LabelReaderUnavailable, "rejected the request"),
        (anthropic.InternalServerError("oops", response=httpx2.Response(500, request=REQUEST), body=None), LabelReaderUnavailable, "could not reach Claude"),
        (anthropic.APIConnectionError(request=REQUEST), LabelReaderUnavailable, "could not reach Claude"),
        (anthropic.AnthropicError("no credentials found"), LabelReaderUnavailable, "no usable Anthropic credentials"),
    ],
)
def test_reader_errors_are_sorted_for_the_api(error: Exception, kind: type[Exception], message: str) -> None:
    reader = ClaudeLabelReader(fake_client(FakeMessages(error=error)), "claude-opus-5-5", "low")
    with pytest.raises(kind, match=message):
        reader.read([LabelImage("image/jpeg", JPEG)])
