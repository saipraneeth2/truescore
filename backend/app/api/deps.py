"""Request-scoped dependencies."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session, sessionmaker

from app.ingestion.base import ProductLookup
from app.ingestion.label_photo import AdditiveRatings, LabelReader
from app.models import Product
from app.scoring.config import ScoringConfig
from app.services.config_store import ConfigStore
from app.services.scoring import load_product


def get_session(request: Request) -> Iterator[Session]:
    """One session per request, committed on success (score records are written
    lazily on first read) and rolled back on error."""
    factory: sessionmaker[Session] = request.app.state.sessionmaker
    with factory() as session:
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


def get_scoring_config(request: Request) -> ScoringConfig:
    store: ConfigStore = request.app.state.config_store
    return store.get()


def get_product_lookup(request: Request) -> ProductLookup | None:
    lookup: ProductLookup | None = request.app.state.product_lookup
    return lookup


def get_label_reader(request: Request) -> LabelReader | None:
    reader: LabelReader | None = request.app.state.label_reader
    return reader


def get_additive_ratings(request: Request) -> AdditiveRatings | None:
    ratings: AdditiveRatings | None = request.app.state.additive_ratings
    return ratings


SessionDep = Annotated[Session, Depends(get_session)]
ConfigDep = Annotated[ScoringConfig, Depends(get_scoring_config)]
LookupDep = Annotated[ProductLookup | None, Depends(get_product_lookup)]
LabelReaderDep = Annotated[LabelReader | None, Depends(get_label_reader)]
RatingsDep = Annotated[AdditiveRatings | None, Depends(get_additive_ratings)]


def require_product(session: Session, product_id: int) -> Product:
    product = load_product(session, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail=f"No product with id {product_id}.")
    return product
