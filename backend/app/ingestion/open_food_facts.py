"""Open Food Facts: real packaged-food products, looked up one barcode at a time.

Open Food Facts (https://world.openfoodfacts.org) is an open database of food labels
under the Open Database License. Its official read API is used; nothing is scraped.

What it supplies maps onto the label-only food method: additives (with EFSA
overexposure ratings from its additives taxonomy), the NOVA processing group and
nutrients per 100 g. A value it leaves blank is left out here, so the score shows it as
missing instead of treating it as 0. It has no reviews.

map_product() is pure and unit-tested against saved API responses; the client is the
only part that does network I/O.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from app.ingestion.base import LookupUnavailable, SingleProductSource, SourceProduct
from app.ingestion.nutrition import apply_logical_zeros
from app.ingestion.sources import OPEN_FOOD_FACTS
from app.ingestion.whole_foods import WholeFoodReference, apply_whole_food, load_reference, match_whole_food
from app.scoring.adapters.food import UNRATED_RISK

SOURCE_NAME = "Open Food Facts"
EFSA_SOURCE = "EFSA additive ratings (via Open Food Facts)"
DEFAULT_BASE_URL = "https://world.openfoodfacts.org"
DEFAULT_USER_AGENT = "TrueScore/0.1 (open product-rating MVP)"

PRODUCT_FIELDS = (
    "code",
    "product_name",
    "product_name_en",
    "generic_name",
    "generic_name_en",
    "brands",
    "compared_to_category",
    "categories_hierarchy",
    "nova_group",
    "additives_tags",
    "ingredients_n",
    "ingredients_text",
    "ingredients_text_en",
    "lang",
    "nutriments",
)

# OFF's EFSA overexposure rating -> TrueScore risk tier. "en:no" means no or very low
# risk of exceeding the acceptable daily intake.
EFSA_RISK_TIERS = {"en:high": "high", "en:moderate": "moderate", "en:no": "low"}

# nutrition_per_100g key -> (OFF nutriment, factor to TrueScore's unit).
NUTRIENTS: dict[str, tuple[str, float]] = {
    "energy_kcal": ("energy-kcal_100g", 1.0),
    "protein_g": ("proteins_100g", 1.0),
    "fiber_g": ("fiber_100g", 1.0),
    "sugars_g": ("sugars_100g", 1.0),
    "saturated_fat_g": ("saturated-fat_100g", 1.0),
    "sodium_mg": ("sodium_100g", 1000.0),
}
# Unit conversions used only when the direct value is blank: energy printed in kJ only,
# or salt printed instead of sodium (salt = sodium x 2.5).
FALLBACK_NUTRIENTS: dict[str, tuple[str, float]] = {
    "energy_kcal": ("energy-kj_100g", 1 / 4.184),
    "sodium_mg": ("salt_100g", 1000.0 / 2.5),
}

# 'en:e340iii' -> 'en:e340': EFSA rates an additive group, and OFF often stores the
# rating only on the group's code.
_SUBCODE = re.compile(r"^(.+:e\d+)[a-z]+$")

# Bump when map_product() changes what it extracts; stored products mapped by an older
# version are fetched again on their next scan.
MAPPING_VERSION = 3
MAPPING_VERSION_KEY = "open_food_facts_mapping"

MAX_NAME = 200
MAX_BRAND = 120
MAX_SUBCATEGORY = 64


# --- Pure mapping -------------------------------------------------------------------


def _number(value: Any) -> float | None:
    """A finite number from a JSON number or numeric string (OFF sends both)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        result = float(value)
    elif isinstance(value, str):
        try:
            result = float(value.strip())
        except ValueError:
            return None
    else:
        return None
    return result if math.isfinite(result) else None


def _text(value: Any) -> str:
    """The string with runs of whitespace (tabs, newlines) collapsed, or ""."""
    return " ".join(value.split()) if isinstance(value, str) else ""


def _first_text(product: Mapping[str, Any], *keys: str) -> str:
    for key in keys:
        text = _text(product.get(key))
        if text:
            return text
    return ""


def pretty_tag(tag: str) -> str:
    """'en:breakfast-cereals' -> 'Breakfast cereals'."""
    words = tag.split(":", 1)[-1].replace("-", " ").strip()
    return words[:1].upper() + words[1:]


def ingredients_known(product: Mapping[str, Any]) -> bool:
    """Open Food Facts derives additives from the ingredient list, so an empty additive
    list only means "no additives" when it has the ingredients."""
    count = _number(product.get("ingredients_n"))
    return (count is not None and count > 0) or bool(_text(product.get("ingredients_text")))


def additive_tags(product: Mapping[str, Any]) -> list[str]:
    """The product's additive tags, without a parent code when a more specific one is
    listed too (OFF lists both 'en:e340' and 'en:e340iii' for one additive)."""
    raw = product.get("additives_tags")
    tags = [tag for tag in raw if isinstance(tag, str) and tag] if isinstance(raw, list) else []
    unique = list(dict.fromkeys(tags))
    return [
        tag
        for tag in unique
        if not any(
            other != tag and other.startswith(tag) and other[len(tag):].isalpha()
            for other in unique
        )
    ]


def parent_tag(tag: str) -> str | None:
    match = _SUBCODE.match(tag)
    return match.group(1) if match else None


def taxonomy_tags(tags: Sequence[str]) -> list[str]:
    """The tags to look up: each additive and the group code it belongs to."""
    wanted: dict[str, None] = {}
    for tag in tags:
        wanted.setdefault(tag, None)
        parent = parent_tag(tag)
        if parent is not None:
            wanted.setdefault(parent, None)
    return list(wanted)


def additive_code(tag: str) -> str:
    """'en:e340iii' -> 'E340iii' (E-number capitalized, sub-code letters kept)."""
    raw = tag.split(":", 1)[-1]
    return raw[:1].upper() + raw[1:]


def _additive_name(tag: str, entry: Mapping[str, Any] | None) -> str:
    names = entry.get("name") if entry else None
    name = _text(names.get("en")) if isinstance(names, Mapping) else ""
    if " - " in name:
        name = name.split(" - ", 1)[1]
    return name or additive_code(tag)


def _efsa_tier(entry: Mapping[str, Any] | None) -> str | None:
    ratings = entry.get("efsa_evaluation_overexposure_risk") if entry else None
    rating = ratings.get("en") if isinstance(ratings, Mapping) else None
    return EFSA_RISK_TIERS.get(rating) if isinstance(rating, str) else None


def _additive_risk(tag: str, taxonomy: Mapping[str, Mapping[str, Any]]) -> str:
    """The additive's own EFSA tier, else its group's, else unrated."""
    tier = _efsa_tier(taxonomy.get(tag))
    parent = parent_tag(tag)
    if tier is None and parent is not None:
        tier = _efsa_tier(taxonomy.get(parent))
    return tier or UNRATED_RISK


def map_additives(
    tags: Sequence[str], taxonomy: Mapping[str, Mapping[str, Any]]
) -> list[dict[str, str]]:
    return [
        {
            "code": additive_code(tag),
            "name": _additive_name(tag, taxonomy.get(tag)),
            "risk": _additive_risk(tag, taxonomy),
        }
        for tag in tags
    ]


def map_nutrition(nutriments: Any) -> dict[str, float]:
    """Nutrients per 100 g (or 100 ml) that the label source actually has."""
    if not isinstance(nutriments, Mapping):
        return {}
    values: dict[str, float] = {}
    for key, (field, factor) in NUTRIENTS.items():
        value = _number(nutriments.get(field))
        if value is None and key in FALLBACK_NUTRIENTS:
            fallback_field, factor = FALLBACK_NUTRIENTS[key]
            value = _number(nutriments.get(fallback_field))
        if value is not None and value >= 0:
            values[key] = round(value * factor, 3)
    return values


def english_ingredients(product: Mapping[str, Any]) -> str:
    """The ingredient list in English, or "" when there is none (TrueScore's NOVA
    markers are English words, so another language could not be classified)."""
    english = _text(product.get("ingredients_text_en"))
    if english:
        return english
    if _text(product.get("lang")) == "en":
        return _text(product.get("ingredients_text"))
    return ""


def label_totals(nutriments: Any) -> dict[str, float | None]:
    """Total fat and carbohydrate per 100 g, for the logical-zero rules."""
    if not isinstance(nutriments, Mapping):
        return {"fat": None, "carbohydrate": None}
    return {
        "fat": _number(nutriments.get("fat_100g")),
        "carbohydrate": _number(nutriments.get("carbohydrates_100g")),
    }


def _nova_group(value: Any) -> int | None:
    group = _number(value)
    if group is None or group != int(group) or not 1 <= int(group) <= 4:
        return None
    return int(group)


def _subcategory(product: Mapping[str, Any]) -> str:
    compared = _text(product.get("compared_to_category"))
    if compared:
        return pretty_tag(compared)[:MAX_SUBCATEGORY]
    hierarchy = product.get("categories_hierarchy")
    if isinstance(hierarchy, list):
        tags = [tag for tag in hierarchy if isinstance(tag, str) and tag]
        if tags:
            return pretty_tag(tags[-1])[:MAX_SUBCATEGORY]
    return "Packaged food"


def _tags(value: Any) -> list[str]:
    return [tag for tag in value if isinstance(tag, str)] if isinstance(value, list) else []


def map_product(
    barcode: str,
    product: Mapping[str, Any],
    additive_taxonomy: Mapping[str, Mapping[str, Any]],
    whole_foods: WholeFoodReference | None = None,
) -> SourceProduct:
    """One Open Food Facts product as a TrueScore SourceProduct.

    Only fields the label source actually has are set; the label-only method reports
    any it needs and does not find as missing data. A product with no ingredient list
    that is one fresh food (see whole_foods.py) becomes its own single ingredient.
    """
    code = _text(product.get("code")) or barcode
    attributes: dict[str, Any] = {MAPPING_VERSION_KEY: MAPPING_VERSION}
    field_sources: dict[str, tuple[str, ...]] = {}

    if ingredients_known(product):
        additives = map_additives(additive_tags(product), additive_taxonomy)
        attributes["additives"] = additives
        rated = any(item["risk"] != UNRATED_RISK for item in additives)
        field_sources["additives"] = (SOURCE_NAME, EFSA_SOURCE) if rated else (SOURCE_NAME,)
        english = english_ingredients(product)
        if english:
            attributes["ingredients_text"] = english
            field_sources["ingredients_text"] = (SOURCE_NAME,)

    nova = _nova_group(product.get("nova_group"))
    if nova is not None:
        attributes["nova_group"] = nova
        field_sources["nova_group"] = (SOURCE_NAME,)

    nutrition, zeroed = apply_logical_zeros(
        map_nutrition(product.get("nutriments")), label_totals(product.get("nutriments"))
    )
    if nutrition:
        attributes["nutrition_per_100g"] = nutrition
        field_sources["nutrition_per_100g"] = (SOURCE_NAME,)
    if zeroed:
        attributes["nutrition_zero_because"] = zeroed

    name = _first_text(product, "product_name", "product_name_en", "generic_name_en", "generic_name")
    brands = _text(product.get("brands"))
    brand = brands.split(",")[0].strip() if brands else ""
    generic = _first_text(product, "generic_name_en", "generic_name")

    if not ingredients_known(product):
        reference = whole_foods if whole_foods is not None else load_reference()
        food = match_whole_food([name, generic], _tags(product.get("categories_hierarchy")), reference)
        if food is not None:
            attributes, field_sources = apply_whole_food(attributes, field_sources, food)
    return SourceProduct(
        barcode=code,
        name=(name or f"Unnamed product {code}")[:MAX_NAME],
        brand=(brand or "Unknown brand")[:MAX_BRAND],
        category="food",
        subcategory=_subcategory(product),
        price_cents=None,
        currency="USD",
        description=generic if generic != name else "",
        attributes=attributes,
        field_sources=field_sources,
        data_source=OPEN_FOOD_FACTS,
    )


class OpenFoodFactsSource(SingleProductSource):
    """A ProductSource holding one product fetched from Open Food Facts."""

    def __init__(self, product: SourceProduct) -> None:
        super().__init__(product, SOURCE_NAME)


# --- Network client -----------------------------------------------------------------

# (url, headers, timeout seconds) -> (HTTP status, body)
Fetch = Callable[[str, Mapping[str, str], float], tuple[int, bytes]]


def urllib_fetch(url: str, headers: Mapping[str, str], timeout: float) -> tuple[int, bytes]:
    request = Request(url, headers=dict(headers))
    try:
        with urlopen(request, timeout=timeout) as response:
            status: int = response.status
            body: bytes = response.read()
            return status, body
    except HTTPError as error:
        return error.code, error.read()
    except (URLError, TimeoutError, OSError) as error:
        raise LookupUnavailable(f"could not reach Open Food Facts: {error}") from error


class OpenFoodFactsClient:
    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: float = 8.0,
        fetch: Fetch = urllib_fetch,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {"User-Agent": user_agent, "Accept": "application/json"}
        self.timeout = timeout
        self.fetch = fetch

    def _get_json(self, url: str, not_found_ok: bool) -> Any | None:
        status, body = self.fetch(url, self.headers, self.timeout)
        if status == 404 and not_found_ok:
            return None
        if status != 200:
            raise LookupUnavailable(f"Open Food Facts answered HTTP {status}")
        try:
            return json.loads(body)
        except ValueError as error:
            raise LookupUnavailable("Open Food Facts sent a response that is not JSON") from error

    def product(self, barcode: str) -> Mapping[str, Any] | None:
        """The product's fields, or None when Open Food Facts does not have it."""
        query = urlencode({"fields": ",".join(PRODUCT_FIELDS)}, safe=",")
        url = f"{self.base_url}/api/v2/product/{quote(barcode)}.json?{query}"
        data = self._get_json(url, not_found_ok=True)
        if not isinstance(data, Mapping) or data.get("status") != 1:
            return None
        product = data.get("product")
        return product if isinstance(product, Mapping) else None

    def additive_taxonomy(self, tags: Sequence[str]) -> dict[str, Mapping[str, Any]]:
        """Name and EFSA overexposure rating for each tag asked for."""
        if not tags:
            return {}
        query = urlencode(
            {
                "tagtype": "additives",
                "tags": ",".join(tags),
                "fields": "name,efsa_evaluation_overexposure_risk",
            },
            safe=",:",
        )
        data = self._get_json(f"{self.base_url}/api/v2/taxonomy?{query}", not_found_ok=False)
        if not isinstance(data, Mapping):
            raise LookupUnavailable("Open Food Facts sent an unexpected taxonomy response")
        return {str(tag): entry for tag, entry in data.items() if isinstance(entry, Mapping)}


class OpenFoodFactsLookup:
    """ProductLookup backed by the Open Food Facts API."""

    def __init__(self, client: OpenFoodFactsClient) -> None:
        self.client = client

    def find(self, barcode: str) -> OpenFoodFactsSource | None:
        product = self.client.product(barcode)
        if product is None:
            return None
        tags = additive_tags(product) if ingredients_known(product) else []
        taxonomy = self.client.additive_taxonomy(taxonomy_tags(tags))
        return OpenFoodFactsSource(map_product(barcode, product, taxonomy))
