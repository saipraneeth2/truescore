"""End-to-end engine behaviour: bands, verdicts, the insufficient-data rule, and
weights coming from weights.yaml."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from app.scoring.config import DEFAULT_WEIGHTS_PATH, ConfigError, ScoringConfig, load_config, parse_config
from app.scoring.engine import band_for, compute_true_score
from tests.conftest import config_from
from tests.factories import (
    electronics_attributes,
    food_attributes,
    genuine_reviews,
    product,
    template_cluster,
    without,
)

GOOD = [5, 4, 5, 4, 4, 5, 3, 4, 5, 4]


@pytest.mark.parametrize(
    ("score", "key", "label"),
    [(0, "red", "Poor"), (39, "red", "Poor"), (40, "amber", "Fair"), (69, "amber", "Fair"), (70, "green", "Good"), (100, "green", "Good")],
)
def test_band_boundaries(config: ScoringConfig, score: int, key: str, label: str) -> None:
    band = band_for(score, config.bands)
    assert (band.key, band.label) == (key, label)


def test_scored_result_carries_methodology_and_sources(config: ScoringConfig) -> None:
    result = compute_true_score(product("food", food_attributes(), genuine_reviews(GOOD)), config)
    assert result.status == "scored"
    assert result.true_score is not None and result.band is not None
    assert result.band == band_for(result.true_score, config.bands)
    assert result.methodology_version == config.methodology_version
    assert result.config_hash == config.config_hash
    assert result.adapter == "food"
    assert result.missing_fields == () and result.insufficient_reasons == ()
    assert {source.kind for source in result.sources} == {"data", "reviews"}
    assert result.review_stats.total == len(GOOD)
    assert result.verdict and not result.verdict.startswith("Insufficient")


def test_missing_ingredients_returns_insufficient_data_not_a_number(config: ScoringConfig) -> None:
    item = product("food", without(food_attributes(), "ingredients"), genuine_reviews(GOOD))
    result = compute_true_score(item, config)
    assert result.status == "insufficient_data"
    assert result.true_score is None
    assert result.band is None
    assert result.missing_fields == ("ingredients",)
    assert result.verdict == "Insufficient data: missing ingredients."
    assert result.insufficient_reasons == ("Missing ingredients.",)


def test_too_few_authentic_reviews_returns_insufficient_data(config: ScoringConfig) -> None:
    item = product("electronics", electronics_attributes(), [*genuine_reviews([4, 5, 4]), *template_cluster(9)])
    result = compute_true_score(item, config)
    assert result.true_score is None
    assert "reviews" in result.missing_fields
    assert result.verdict.startswith("Insufficient data: only 3.0 effective authentic reviews")
    assert result.review_stats.excluded == 9


def test_verdict_mentions_large_exclusions(config: ScoringConfig) -> None:
    item = product("food", food_attributes(), [*genuine_reviews(GOOD * 2), *template_cluster(6)])
    result = compute_true_score(item, config)
    assert result.true_score is not None
    assert result.verdict.endswith("6 suspicious reviews removed.")


def test_changing_a_weight_in_the_yaml_file_changes_the_score(tmp_path: Path) -> None:
    """Acceptance criterion 6: edit weights.yaml, get a different score, no code change."""
    path = tmp_path / "weights.yaml"
    original = DEFAULT_WEIGHTS_PATH.read_text(encoding="utf-8")
    path.write_text(original, encoding="utf-8")
    item = product("food", food_attributes(), genuine_reviews(GOOD))
    before = compute_true_score(item, load_config(path))

    data = yaml.safe_load(original)
    data["adapters"]["food"]["sub_scores"]["nutrient_density"]["weight"] = 0.8
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    after = compute_true_score(item, load_config(path))

    assert before.true_score is not None and after.true_score is not None
    assert after.true_score < before.true_score  # nutrient density (46) now dominates
    assert after.config_hash != before.config_hash
    weights_after = {sub.key: sub.weight for sub in after.sub_scores}
    assert weights_after["nutrient_density"] == pytest.approx(0.8 / 1.6)


def test_changing_a_signal_multiplier_changes_exclusions(config: ScoringConfig, raw_weights: dict[str, Any]) -> None:
    item = product("food", food_attributes(), [*genuine_reviews(GOOD), *template_cluster(5)])
    raw_weights["authenticity"]["signals"]["near_duplicate_text"]["multiplier"] = 0.9
    lenient = config_from(raw_weights)
    assert compute_true_score(item, config).review_stats.excluded == 5
    assert compute_true_score(item, lenient).review_stats.excluded == 0


def test_comment_only_edits_keep_the_config_hash() -> None:
    original = DEFAULT_WEIGHTS_PATH.read_text(encoding="utf-8")
    assert parse_config(original).config_hash == parse_config("# a note\n" + original).config_hash


def test_review_verdicts_cover_every_review(config: ScoringConfig) -> None:
    reviews = [*genuine_reviews(GOOD), *template_cluster(4)]
    result = compute_true_score(product("food", food_attributes(), reviews), config)
    assert {verdict.review_id for verdict in result.review_verdicts} == {r.review_id for r in reviews}


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("bands", 1, "min"), 45, "contiguous"),
        (("adapters", "food", "sub_scores", "additive_risk", "weight"), -1, "greater than or equal"),
        (("authenticity", "exclusion_threshold"), 1.5, "less than or equal"),
        (("adapters", "food_label", "parameters", "unrated_additive_risk"), "unknown", "must be one of the risk tiers"),
        (("source_adapters", "open_food_facts"), "astrology", "food_label"),
    ],
)
def test_invalid_weights_are_rejected(raw_weights: dict[str, Any], path: tuple[Any, ...], value: Any, message: str) -> None:
    target: Any = raw_weights
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ConfigError, match=message):
        config_from(raw_weights)


def test_unknown_sub_score_is_rejected(raw_weights: dict[str, Any]) -> None:
    raw_weights["adapters"]["generic"]["sub_scores"]["sparkle"] = {"label": "x", "description": "x", "weight": 1}
    with pytest.raises(ConfigError, match="unknown=\\['sparkle'\\]"):
        config_from(raw_weights)


def test_data_source_picks_the_scoring_method(config: ScoringConfig) -> None:
    label_only = {
        "additives": [],
        "nova_group": 3,
        "nutrition_per_100g": {
            "energy_kcal": 400,
            "protein_g": 8,
            "fiber_g": 3,
            "sugars_g": 20,
            "saturated_fat_g": 4,
            "sodium_mg": 300,
        },
    }
    from_label_source = replace(product("food", label_only, []), data_source="open_food_facts")
    result = compute_true_score(from_label_source, config)
    assert result.adapter == "food_label"
    assert result.uses_reviews is False
    assert result.status == "scored"
    assert result.review_stats.total == 0

    # The same data from the demo catalogue goes through the full Food method, which
    # needs ingredients, allergens, serving size and reviews too.
    demo = compute_true_score(product("food", label_only, []), config)
    assert demo.adapter == "food"
    assert demo.status == "insufficient_data"
