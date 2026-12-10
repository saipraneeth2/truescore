"""TrueScore API.

    uvicorn app.main:app --reload
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.api import products, scores
from app.db import make_engine, make_sessionmaker
from app.models import Base, Product
from app.schemas import HealthResponse
from app.scoring.config import ConfigError
from app.services.config_store import ConfigStore
from app.settings import Settings, get_settings

API_PREFIX = "/api/v1"


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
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

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    app.include_router(products.router, prefix=API_PREFIX)
    app.include_router(scores.router, prefix=API_PREFIX)

    @app.exception_handler(ConfigError)
    async def config_error(_: Request, error: ConfigError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": f"Scoring configuration is invalid: {error}"})

    @app.get("/health", response_model=HealthResponse, response_model_by_alias=True, tags=["health"])
    def health() -> HealthResponse:
        store: ConfigStore = app.state.config_store
        with Session(db_engine) as session:
            count = session.scalar(select(func.count()).select_from(Product)) or 0
        return HealthResponse(status="ok", methodology_version=store.get().methodology_version, products=count)

    return app


app = create_app()
