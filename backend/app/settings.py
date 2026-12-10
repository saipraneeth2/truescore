"""Runtime settings, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from app.ingestion.label_photo import Effort, parse_effort
from app.ingestion.open_food_facts import DEFAULT_BASE_URL, DEFAULT_USER_AGENT
from app.scoring.config import DEFAULT_WEIGHTS_PATH

DEFAULT_DATABASE_URL = "postgresql+psycopg://truescore:truescore@localhost:5432/truescore"
DEFAULT_LABEL_READER_MODEL = "claude-opus-5-5"
# Reading printed text needs little reasoning; low effort keeps a scan fast.
DEFAULT_LABEL_READER_EFFORT: Effort = "low"
TRUTHY = {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_url: str
    weights_path: Path
    cors_origins: tuple[str, ...]
    # Look up barcodes that are not in the database on Open Food Facts.
    open_food_facts_enabled: bool = False
    open_food_facts_url: str = DEFAULT_BASE_URL
    open_food_facts_user_agent: str = DEFAULT_USER_AGENT
    open_food_facts_timeout: float = 8.0
    # Read label photos with Claude when a product's data is missing.
    label_reader_enabled: bool = False
    label_reader_model: str = DEFAULT_LABEL_READER_MODEL
    label_reader_effort: Effort = DEFAULT_LABEL_READER_EFFORT


def anthropic_credentials_present() -> bool:
    """Whether the Anthropic SDK will find credentials: an API key or token in the
    environment, or a profile saved by `ant auth login`."""
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    config_home = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    return (config_home / "anthropic").is_dir()


def label_reader_wanted(value: str) -> bool:
    """TRUESCORE_LABEL_READER: on, off, or auto (on when credentials are present)."""
    mode = value.strip().lower()
    if mode in TRUTHY:
        return True
    if mode == "auto":
        return anthropic_credentials_present()
    return False


def get_settings() -> Settings:
    origins = os.environ.get("TRUESCORE_CORS_ORIGINS", "*")
    return Settings(
        database_url=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        weights_path=Path(os.environ.get("TRUESCORE_WEIGHTS_PATH", str(DEFAULT_WEIGHTS_PATH))),
        cors_origins=tuple(origin.strip() for origin in origins.split(",") if origin.strip()),
        open_food_facts_enabled=os.environ.get("TRUESCORE_OPEN_FOOD_FACTS", "on").strip().lower() in TRUTHY,
        open_food_facts_url=os.environ.get("TRUESCORE_OPEN_FOOD_FACTS_URL", DEFAULT_BASE_URL),
        open_food_facts_user_agent=os.environ.get("TRUESCORE_OPEN_FOOD_FACTS_USER_AGENT", DEFAULT_USER_AGENT),
        open_food_facts_timeout=float(os.environ.get("TRUESCORE_OPEN_FOOD_FACTS_TIMEOUT", "8")),
        label_reader_enabled=label_reader_wanted(os.environ.get("TRUESCORE_LABEL_READER", "auto")),
        label_reader_model=os.environ.get("TRUESCORE_LABEL_READER_MODEL", DEFAULT_LABEL_READER_MODEL),
        label_reader_effort=parse_effort(os.environ.get("TRUESCORE_LABEL_READER_EFFORT", DEFAULT_LABEL_READER_EFFORT)),
    )
