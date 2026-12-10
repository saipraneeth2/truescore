from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest
import yaml
from sqlalchemy import Engine

from app.db import make_engine
from app.models import Base
from app.scoring.config import DEFAULT_WEIGHTS_PATH, ScoringConfig, load_config, parse_config
from app.seed.seed_data import SyntheticDataset, generate_dataset, seed_database


@pytest.fixture(scope="session")
def config() -> ScoringConfig:
    return load_config(DEFAULT_WEIGHTS_PATH)


@pytest.fixture()
def raw_weights() -> dict[str, Any]:
    """weights.yaml as a plain dict, for tests that derive a modified config."""
    data = yaml.safe_load(DEFAULT_WEIGHTS_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def config_from(data: dict[str, Any]) -> ScoringConfig:
    return parse_config(yaml.safe_dump(data))


# --- Seeded database shared by the seed and API tests ------------------------------


@pytest.fixture(scope="session")
def dataset() -> SyntheticDataset:
    return generate_dataset()


@pytest.fixture(scope="session")
def seeded_engine(dataset: SyntheticDataset, config: ScoringConfig) -> Iterator[Engine]:
    """In-memory SQLite by default; set TRUESCORE_TEST_DATABASE_URL to run the same
    tests against PostgreSQL (the database is dropped and recreated)."""
    url = os.environ.get("TRUESCORE_TEST_DATABASE_URL", "sqlite://")
    engine = make_engine(url)
    seed_database(engine, config, dataset=dataset)
    yield engine
    if not url.startswith("sqlite"):
        Base.metadata.drop_all(engine)
    engine.dispose()
