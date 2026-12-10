"""Label photos: the nutrition panel and ingredient list read from photos of the package.

When no data source has a product, or has it with gaps, the app can send photos of the
label. Claude reads what is printed (ClaudeLabelReader, the only part that calls a
model) into a LabelReading. Everything after that is deterministic and unit-tested:
per-serving values become per-100 g values, the logical-zero rules apply, additive
codes get their EFSA ratings from Open Food Facts' taxonomy, and the result is merged
into the product, overriding only the fields the photo supplied.

The photos themselves are not stored.
"""

from __future__ import annotations

import base64
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal, Protocol, get_args

import anthropic
from anthropic.types.beta import (
    BetaImageBlockParam,
    BetaMessageParam,
    BetaOutputConfigParam,
    BetaTextBlockParam,
)
from pydantic import BaseModel, ConfigDict

from app.ingestion.base import SingleProductSource, SourceProduct
from app.ingestion.nutrition import apply_logical_zeros
from app.ingestion.open_food_facts import map_additives, taxonomy_tags
from app.ingestion.sources import LABEL_PHOTO
from app.ingestion.whole_foods import WholeFoodReference, apply_whole_food, load_reference, match_whole_food

PHOTO_SOURCE = "Label photo (read by Claude)"
LABEL_PHOTO_KEY = "label_photo"
MAX_IMAGES = 3
MAX_IMAGE_BYTES = 5_000_000
MediaType = Literal["image/jpeg", "image/png", "image/gif", "image/webp"]
MEDIA_TYPES: frozenset[str] = frozenset(get_args(MediaType))
Effort = Literal["low", "medium", "high", "xhigh", "max"]
EFFORTS: tuple[str, ...] = get_args(Effort)
_E_CODE = re.compile(r"^E\d{3,4}[a-z]*$", re.IGNORECASE)


class LabelReadError(ValueError):
    """The photos could not be read as a food label; the message is for the user."""


class LabelReaderUnavailable(RuntimeError):
    """The model could not be reached or is not set up."""


@dataclass(frozen=True)
class LabelImage:
    media_type: MediaType
    data: bytes


def _media_type(value: str) -> MediaType | None:
    for option in get_args(MediaType):
        if value == option:
            known: MediaType = option
            return known
    return None


def parse_effort(value: str) -> Effort:
    for option in get_args(Effort):
        if value.strip().lower() == option:
            effort: Effort = option
            return effort
    raise ValueError(f"label reader effort must be one of {', '.join(EFFORTS)}, not {value!r}")


def decode_image(media_type: str, data: str) -> LabelImage:
    """A base64 image from the app, checked against the formats and size Claude takes."""
    kind = _media_type(media_type)
    if kind is None:
        raise LabelReadError(f"Photos must be JPEG, PNG, WebP or GIF, not {media_type}.")
    try:
        raw = base64.b64decode(data, validate=True)
    except ValueError as error:
        raise LabelReadError("A photo arrived damaged. Try taking it again.") from error
    if not raw:
        raise LabelReadError("A photo arrived empty. Try taking it again.")
    if len(raw) > MAX_IMAGE_BYTES:
        raise LabelReadError("A photo is larger than 5 MB. Take it again a little further away.")
    return LabelImage(media_type=kind, data=raw)


class LabelReading(BaseModel):
    """What Claude reports from the photos: printed values only, nulls for anything
    not printed or not legible."""

    model_config = ConfigDict(extra="forbid")

    is_food_label: bool
    product_name: str | None
    brand: str | None
    product_type: str | None
    nutrition_basis: Literal["per_100g", "per_serving", "not_visible"]
    serving_size_g: float | None
    energy_kcal: float | None
    fat_g: float | None
    saturated_fat_g: float | None
    carbohydrate_g: float | None
    sugars_g: float | None
    fiber_g: float | None
    protein_g: float | None
    sodium_mg: float | None
    ingredients_text: str | None
    additive_codes: list[str]
    problems: str | None


def _nullable(kind: str) -> dict[str, Any]:
    return {"anyOf": [{"type": kind}, {"type": "null"}]}


# JSON schema for structured output; mirrors LabelReading.
READING_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "is_food_label": {"type": "boolean"},
        "product_name": _nullable("string"),
        "brand": _nullable("string"),
        "product_type": _nullable("string"),
        "nutrition_basis": {"type": "string", "enum": ["per_100g", "per_serving", "not_visible"]},
        "serving_size_g": _nullable("number"),
        "energy_kcal": _nullable("number"),
        "fat_g": _nullable("number"),
        "saturated_fat_g": _nullable("number"),
        "carbohydrate_g": _nullable("number"),
        "sugars_g": _nullable("number"),
        "fiber_g": _nullable("number"),
        "protein_g": _nullable("number"),
        "sodium_mg": _nullable("number"),
        "ingredients_text": _nullable("string"),
        "additive_codes": {"type": "array", "items": {"type": "string"}},
        "problems": _nullable("string"),
    },
    "required": list(LabelReading.model_fields),
    "additionalProperties": False,
}

SYSTEM_PROMPT = """You read photos of food packaging for a product-rating app. Report only what is printed on the package; the app turns your reading into a score, so a guessed number would mislead people.

- is_food_label: true when the photos show a food or drink package with a nutrition panel, an ingredient list, or both.
- product_name, brand: as printed on the package, or null if not shown. product_type: a short generic name for the kind of product (for example "Tomato ketchup", "Chewing gum"), or null.
- Nutrition: copy the values from the nutrition panel. If the panel has a per-100 g or per-100 ml column, use it and set nutrition_basis to "per_100g". Otherwise use the per-serving values, set nutrition_basis to "per_serving", and give serving_size_g, the serving size in grams (or millilitres for drinks) as printed. If no nutrition panel is visible, set nutrition_basis to "not_visible" and every nutrient to null.
- energy_kcal is Calories (kcal). Grams for fat, saturated fat, total carbohydrate, sugars (total sugars), fibre and protein; milligrams for sodium. If a nutrient is not printed or you cannot read it with certainty, use null. A value printed as "0g" or "0mg" is 0. When the panel says a product is "not a significant source of" a nutrient, use 0 for that nutrient.
- ingredients_text: the ingredient list copied word for word in English, without the leading "Ingredients:", or null if no ingredient list is visible or legible.
- additive_codes: the E-number of each food additive named in that ingredient list (for example citric acid is E330, soy lecithin E322, sucralose E955, caramel color E150a). Use the specific sub-code when the ingredient names it. Empty when there are none or no ingredient list.
- problems: a short note on anything you could not read, or null."""

USER_PROMPT = "Read the nutrition panel and the ingredient list in these photos of one product."


class LabelReader(Protocol):
    def read(self, images: Sequence[LabelImage]) -> LabelReading: ...


class AdditiveRatings(Protocol):
    """Name and EFSA rating per additive tag (the Open Food Facts client)."""

    def additive_taxonomy(self, tags: Sequence[str]) -> dict[str, Mapping[str, Any]]: ...


class ClaudeLabelReader:
    """Reads label photos with Claude (structured output, so the reply always parses)."""

    def __init__(self, client: anthropic.Anthropic, model: str, effort: Effort) -> None:
        self.client = client
        self.model = model
        self.effort = effort

    def read(self, images: Sequence[LabelImage]) -> LabelReading:
        content: list[BetaImageBlockParam | BetaTextBlockParam] = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": image.media_type,
                    "data": base64.standard_b64encode(image.data).decode("ascii"),
                },
            }
            for image in images
        ]
        content.append({"type": "text", "text": USER_PROMPT})
        messages: list[BetaMessageParam] = [{"role": "user", "content": content}]
        output_config: BetaOutputConfigParam = {
            "effort": self.effort,
            "format": {"type": "json_schema", "schema": READING_SCHEMA},
        }
        try:
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                # On a safety decline, the API re-runs the request on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=SYSTEM_PROMPT,
                messages=messages,
                output_config=output_config,
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as error:
            raise LabelReaderUnavailable("the server's Anthropic credentials were refused") from error
        except anthropic.RateLimitError as error:
            raise LabelReaderUnavailable("the label reader is rate limited; try again in a minute") from error
        except anthropic.BadRequestError as error:
            # The photos were checked before sending, so a 400 is about the account or
            # this server's request, not something the user can fix by retaking them.
            if "credit balance" in str(error).lower():
                raise LabelReaderUnavailable(
                    "the Anthropic account behind this server has no API credits left"
                ) from error
            raise LabelReaderUnavailable(f"Claude rejected the request ({error.message})") from error
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as error:
            raise LabelReaderUnavailable("could not reach Claude") from error
        except anthropic.AnthropicError as error:
            # Includes missing credentials, raised before any request is sent.
            raise LabelReaderUnavailable("the server has no usable Anthropic credentials") from error
        if response.stop_reason == "refusal":
            raise LabelReadError("Claude declined to read these photos.")
        if response.stop_reason == "max_tokens":
            raise LabelReaderUnavailable("the label reading was cut off")
        text = next((block.text for block in response.content if block.type == "text"), None)
        if text is None:
            raise LabelReaderUnavailable("the label reader returned no reading")
        return LabelReading.model_validate_json(text)


# --- Pure conversion ------------------------------------------------------------------

_NUTRIENTS = {
    "energy_kcal": "energy_kcal",
    "protein_g": "protein_g",
    "fiber_g": "fiber_g",
    "sugars_g": "sugars_g",
    "saturated_fat_g": "saturated_fat_g",
    "sodium_mg": "sodium_mg",
}


def per_100g_factor(reading: LabelReading) -> float | None:
    """Multiplier from the printed basis to per 100 g, or None when it can't be known."""
    if reading.nutrition_basis == "per_100g":
        return 1.0
    if reading.nutrition_basis == "per_serving" and reading.serving_size_g and reading.serving_size_g > 0:
        return 100.0 / reading.serving_size_g
    return None


def _scaled(value: float | None, factor: float) -> float | None:
    if value is None or value < 0:
        return None
    return round(value * factor, 3)


def label_nutrition(reading: LabelReading) -> tuple[dict[str, float], dict[str, str]]:
    """Nutrients per 100 g from the reading, after the logical-zero rules, and the
    reasons for any value those rules set."""
    factor = per_100g_factor(reading)
    if factor is None:
        return {}, {}
    nutrition: dict[str, float] = {}
    for key, field in _NUTRIENTS.items():
        value = _scaled(getattr(reading, field), factor)
        if value is not None:
            nutrition[key] = value
    totals = {"fat": _scaled(reading.fat_g, factor), "carbohydrate": _scaled(reading.carbohydrate_g, factor)}
    return apply_logical_zeros(nutrition, totals)


def additive_tags_from_codes(codes: Sequence[str]) -> list[str]:
    """Open Food Facts tags ("en:e330") for well-formed E-numbers, without duplicates."""
    tags = [f"en:{code.strip().lower()}" for code in codes if _E_CODE.match(code.strip())]
    return list(dict.fromkeys(tags))


def usable(reading: LabelReading) -> bool:
    """Whether the reading has anything to score with."""
    nutrition, _ = label_nutrition(reading)
    return bool(nutrition) or bool(reading.ingredients_text and reading.ingredients_text.strip())


def label_fields(
    reading: LabelReading, additive_taxonomy: Mapping[str, Mapping[str, Any]]
) -> tuple[dict[str, Any], dict[str, tuple[str, ...]]]:
    """The product attributes the photo supplies, and their sources."""
    attributes: dict[str, Any] = {}
    sources: dict[str, tuple[str, ...]] = {}
    nutrition, zeroed = label_nutrition(reading)
    if nutrition:
        attributes["nutrition_per_100g"] = nutrition
        sources["nutrition_per_100g"] = (PHOTO_SOURCE,)
        attributes["nutrition_zero_because"] = zeroed
    ingredients = (reading.ingredients_text or "").strip()
    if ingredients:
        attributes["ingredients_text"] = ingredients
        sources["ingredients_text"] = (PHOTO_SOURCE,)
        attributes["additives"] = map_additives(additive_tags_from_codes(reading.additive_codes), additive_taxonomy)
        sources["additives"] = (PHOTO_SOURCE,)
    return attributes, sources


def rating_tags(reading: LabelReading) -> list[str]:
    """The additive taxonomy entries needed to rate the reading's additives."""
    return taxonomy_tags(additive_tags_from_codes(reading.additive_codes))


@dataclass(frozen=True)
class ExistingProduct:
    """What is already stored for the barcode, if anything."""

    name: str
    brand: str
    category: str
    subcategory: str
    price_cents: int | None
    currency: str
    description: str
    attributes: Mapping[str, Any]
    field_sources: Mapping[str, Sequence[str]]
    data_source: str


PLACEHOLDER_NAME = re.compile(r"^Unnamed product ")
PLACEHOLDER_BRAND = "Unknown brand"
PLACEHOLDER_SUBCATEGORY = "Packaged food"


def merge_label_photo(
    barcode: str,
    existing: ExistingProduct | None,
    reading: LabelReading,
    additive_taxonomy: Mapping[str, Mapping[str, Any]],
    read_at: datetime | None = None,
    whole_foods: WholeFoodReference | None = None,
) -> SourceProduct:
    """The product with the photo's fields laid over what is stored. Fields the photo
    does not supply keep their stored values (a source's NOVA group included; without
    one, the label-only method classifies the photo's ingredient list). Name, brand and
    type fill in only where the stored ones are placeholders."""
    photo_attributes, photo_sources = label_fields(reading, additive_taxonomy)
    attributes: dict[str, Any] = dict(existing.attributes) if existing else {}
    field_sources: dict[str, tuple[str, ...]] = (
        {key: tuple(value) for key, value in existing.field_sources.items()} if existing else {}
    )
    if "nutrition_per_100g" in photo_attributes:
        attributes.pop("nutrition_zero_because", None)
    attributes.update(photo_attributes)
    field_sources.update(photo_sources)
    if "ingredients_text" not in attributes:
        # A single fresh food has no ingredient list to photograph.
        names = [reading.product_type or "", reading.product_name or "", existing.name if existing else ""]
        food = match_whole_food(names, [], whole_foods if whole_foods is not None else load_reference())
        if food is not None:
            attributes, field_sources = apply_whole_food(attributes, field_sources, food)
    when = (read_at or datetime.now(timezone.utc)).isoformat()
    attributes[LABEL_PHOTO_KEY] = {"read_at": when, "fields": sorted(photo_sources)}

    name = existing.name if existing and not PLACEHOLDER_NAME.match(existing.name) else None
    brand = existing.brand if existing and existing.brand != PLACEHOLDER_BRAND else None
    subcategory = existing.subcategory if existing and existing.subcategory != PLACEHOLDER_SUBCATEGORY else None
    return SourceProduct(
        barcode=barcode,
        name=(name or (reading.product_name or "").strip() or f"Unnamed product {barcode}")[:200],
        brand=(brand or (reading.brand or "").strip() or PLACEHOLDER_BRAND)[:120],
        category=existing.category if existing else "food",
        subcategory=(subcategory or (reading.product_type or "").strip().capitalize() or PLACEHOLDER_SUBCATEGORY)[:64],
        price_cents=existing.price_cents if existing else None,
        currency=existing.currency if existing else "USD",
        description=existing.description if existing else "",
        attributes=attributes,
        field_sources=field_sources,
        data_source=existing.data_source if existing else LABEL_PHOTO,
    )


class LabelPhotoSource(SingleProductSource):
    def __init__(self, product: SourceProduct) -> None:
        super().__init__(product, PHOTO_SOURCE)
