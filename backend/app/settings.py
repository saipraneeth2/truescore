"""Runtime settings, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from app.scoring.config import DEFAULT_WEIGHTS_PATH

DEFAULT_DATABASE_URL = "postgresql+psycopg://truescore:truescore@localhost:5432/truescore"


@dataclass(frozen=True)
class Settings:
    database_url: str
    weights_path: Path
    cors_origins: tuple[str, ...]


def get_settings() -> Settings:
    origins = os.environ.get("TRUESCORE_CORS_ORIGINS", "*")
    return Settings(
        database_url=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        weights_path=Path(os.environ.get("TRUESCORE_WEIGHTS_PATH", str(DEFAULT_WEIGHTS_PATH))),
        cors_origins=tuple(origin.strip() for origin in origins.split(",") if origin.strip()),
    )
