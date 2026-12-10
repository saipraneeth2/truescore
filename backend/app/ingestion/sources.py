"""The data sources products can come from, with the labels and links shown for them."""

from __future__ import annotations

from app.scoring.types import DEMO_DATA_SOURCE

OPEN_FOOD_FACTS = "open_food_facts"
LABEL_PHOTO = "label_photo"

DATA_SOURCE_LABELS = {
    DEMO_DATA_SOURCE: "TrueScore demo data",
    OPEN_FOOD_FACTS: "Open Food Facts",
    LABEL_PHOTO: "label photos",
}


def data_source_label(data_source: str) -> str:
    return DATA_SOURCE_LABELS.get(data_source, data_source.replace("_", " ").title())


def product_page_url(data_source: str, barcode: str) -> str | None:
    """Public page for the product at its source, for attribution and checking."""
    if data_source == OPEN_FOOD_FACTS:
        return f"https://world.openfoodfacts.org/product/{barcode}"
    return None
