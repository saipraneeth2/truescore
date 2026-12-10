"""Turning label photos into a stored, scored product."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ingestion.base import LookupUnavailable, ProductLookup
from app.ingestion.label_photo import (
    AdditiveRatings,
    ExistingProduct,
    LabelImage,
    LabelPhotoSource,
    LabelReader,
    LabelReadError,
    merge_label_photo,
    rating_tags,
    usable,
)
from app.ingestion.loader import ingest
from app.models import Product
from app.services.lookup import fetch_and_store
from app.services.scoring import load_product_by_barcode


def _existing(product: Product | None) -> ExistingProduct | None:
    if product is None:
        return None
    return ExistingProduct(
        name=product.name,
        brand=product.brand.name,
        category=product.category,
        subcategory=product.subcategory,
        price_cents=product.price_cents,
        currency=product.currency,
        description=product.description,
        attributes=dict(product.attributes),
        field_sources={key: tuple(value) for key, value in product.field_sources.items()},
        data_source=product.data_source,
    )


def read_label_into_product(
    session: Session,
    barcode: str,
    images: Sequence[LabelImage],
    reader: LabelReader,
    ratings: AdditiveRatings | None,
    lookup: ProductLookup | None,
) -> Product:
    """Read the photos, merge what they show into the barcode's product (creating it if
    no source has it), and store it.

    Raises LabelReadError (message for the user), LabelReaderUnavailable, or
    LookupUnavailable when additive ratings cannot be fetched.
    """
    reading = reader.read(images)
    if not reading.is_food_label:
        raise LabelReadError(
            "That doesn't look like a food label. Photograph the Nutrition Facts panel and the ingredient list."
        )
    if not usable(reading):
        raise LabelReadError(
            "Couldn't read the nutrition panel or the ingredient list. Try again closer, in good light, "
            "with the text filling the frame."
        )

    product = load_product_by_barcode(session, barcode)
    if product is None and lookup is not None:
        try:
            product = fetch_and_store(session, lookup, barcode)
        except LookupUnavailable:
            product = None

    tags = rating_tags(reading)
    taxonomy: dict[str, Any] = {}
    if tags and ratings is not None:
        taxonomy = dict(ratings.additive_taxonomy(tags))

    merged = merge_label_photo(product.barcode if product else barcode, _existing(product), reading, taxonomy)
    try:
        with session.begin_nested():
            ingest(session, LabelPhotoSource(merged))
    except IntegrityError:
        # A concurrent scan stored the barcode first; lay the photo over that row.
        stored = load_product_by_barcode(session, barcode)
        if stored is None:
            raise
        merged = merge_label_photo(stored.barcode, _existing(stored), reading, taxonomy)
        with session.begin_nested():
            ingest(session, LabelPhotoSource(merged))
    session.expire_all()
    stored_product = load_product_by_barcode(session, merged.barcode)
    if stored_product is None:
        raise LookupError(f"product {merged.barcode} was not stored")
    return stored_product
