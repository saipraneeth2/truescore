"""Request-scoped dependencies."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session, sessionmaker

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


SessionDep = Annotated[Session, Depends(get_session)]
ConfigDep = Annotated[ScoringConfig, Depends(get_scoring_config)]


def require_product(session: Session, product_id: int) -> Product:
    product = load_product(session, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail=f"No product with id {product_id}.")
    return product
