"""TrueScore API.

    uvicorn app.main:app --reload
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anthropic
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.api import products, scores
from app.db import make_engine, make_sessionmaker
from app.ingestion.base import ProductLookup
from app.ingestion.label_photo import AdditiveRatings, ClaudeLabelReader, LabelReader
from app.ingestion.open_food_facts import OpenFoodFactsClient, OpenFoodFactsLookup
from app.models import Base, Product
from app.schemas import FeaturesResponse, HealthResponse
from app.scoring.config import ConfigError
from app.services.config_store import ConfigStore
from app.settings import Settings, get_settings

API_PREFIX = "/api/v1"


def build_open_food_facts(settings: Settings) -> OpenFoodFactsClient | None:
    if not settings.open_food_facts_enabled:
        return None
    return OpenFoodFactsClient(
        base_url=settings.open_food_facts_url,
        user_agent=settings.open_food_facts_user_agent,
        timeout=settings.open_food_facts_timeout,
    )


def build_label_reader(settings: Settings) -> LabelReader | None:
    if not settings.label_reader_enabled:
        return None
    # Credentials come from the environment or an `ant auth login` profile.
    client = anthropic.Anthropic(timeout=90.0)
    return ClaudeLabelReader(client, settings.label_reader_model, settings.label_reader_effort)


def create_app(
    settings: Settings | None = None,
    engine: Engine | None = None,
    product_lookup: ProductLookup | None = None,
    label_reader: LabelReader | None = None,
    additive_ratings: AdditiveRatings | None = None,
) -> FastAPI:
    """The API. The optional arguments override the Open Food Facts lookup, the label
    photo reader and the additive ratings that would otherwise be built from settings."""
    settings = settings or get_settings()
    owns_engine = engine is None
    db_engine = engine if engine is not None else make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        Base.metadata.create_all(db_engine)
        yield
        if owns_engine:
            db_engine.dispose()

    app = FastAPI(
        title="TrueScore API",
        version="0.1.0",
        description="Product ratings with a visible methodology and fake reviews filtered out.",
        lifespan=lifespan,
    )
    app.state.engine = db_engine
    app.state.sessionmaker = make_sessionmaker(db_engine)
    app.state.config_store = ConfigStore(settings.weights_path)
    open_food_facts = build_open_food_facts(settings)
    app.state.product_lookup = (
        product_lookup
        if product_lookup is not None
        else (OpenFoodFactsLookup(open_food_facts) if open_food_facts else None)
    )
    app.state.label_reader = label_reader if label_reader is not None else build_label_reader(settings)
    app.state.additive_ratings = additive_ratings if additive_ratings is not None else open_food_facts

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(products.router, prefix=API_PREFIX)
    app.include_router(scores.router, prefix=API_PREFIX)

    @app.exception_handler(ConfigError)
    async def config_error(_: Request, error: ConfigError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": f"Scoring configuration is invalid: {error}"})

    @app.get(f"{API_PREFIX}/features", response_model=FeaturesResponse, response_model_by_alias=True, tags=["health"])
    def features() -> FeaturesResponse:
        """What this server can do beyond the catalogue, so the app shows only what works."""
        return FeaturesResponse(
            product_lookup=app.state.product_lookup is not None,
            label_reader=app.state.label_reader is not None,
        )

    @app.get("/health", response_model=HealthResponse, response_model_by_alias=True, tags=["health"])
    def health() -> HealthResponse:
        store: ConfigStore = app.state.config_store
        with Session(db_engine) as session:
            count = session.scalar(select(func.count()).select_from(Product)) or 0
        return HealthResponse(status="ok", methodology_version=store.get().methodology_version, products=count)

    return app


app = create_app()
