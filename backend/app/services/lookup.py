"""Barcode lookup: the database first, then an on-demand source for products it lacks.

A product fetched from the source is stored like any ingested product, so the next
scan of it is served from the database and its score history is kept.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.barcodes import normalize_barcode
from app.ingestion.base import LookupUnavailable, ProductLookup
from app.ingestion.label_photo import LABEL_PHOTO_KEY
from app.ingestion.loader import ingest
from app.ingestion.open_food_facts import MAPPING_VERSION, MAPPING_VERSION_KEY
from app.ingestion.sources import OPEN_FOOD_FACTS
from app.models import Product
from app.services.scoring import load_product_by_barcode


def fetch_and_store(session: Session, lookup: ProductLookup, barcode: str) -> Product | None:
    """Ask the source for the barcode and store what it returns. None when the barcode
    is not a retail barcode or the source does not have it.

    Raises LookupUnavailable when the source cannot answer.
    """
    code = normalize_barcode(barcode)
    if code is None:
        return None
    source = lookup.find(code)
    if source is None:
        return None
    stored = [record.barcode for record in source.products()]
    try:
        with session.begin_nested():
            ingest(session, source)
    except IntegrityError:
        # A concurrent request stored the same product first; use that row.
        pass
    for candidate in stored:
        product = load_product_by_barcode(session, candidate)
        if product is not None:
            return product
    return None


def refresh_if_outdated(session: Session, lookup: ProductLookup, product: Product) -> Product:
    """Fetch an Open Food Facts product again when it was stored by an older version of
    the mapping, so improvements reach products already scanned. Products with label
    photo data are left alone (the photo is the better source), and so is the stored
    copy when Open Food Facts cannot be reached."""
    attributes = product.attributes
    if product.data_source != OPEN_FOOD_FACTS or LABEL_PHOTO_KEY in attributes:
        return product
    if attributes.get(MAPPING_VERSION_KEY) == MAPPING_VERSION:
        return product
    try:
        refreshed = fetch_and_store(session, lookup, product.barcode)
    except LookupUnavailable:
        return product
    if refreshed is not None:
        session.refresh(refreshed)
    return refreshed or product
