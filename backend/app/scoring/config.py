"""Typed, validated view of weights.yaml.

parse_config() is pure: it turns YAML text into a frozen ScoringConfig. load_config()
is the only function in the scoring package that reads a file, and the engine never
calls it; the service layer does, then hands the parsed config to the engine.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Annotated, ClassVar, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

DEFAULT_WEIGHTS_PATH = Path(__file__).with_name("weights.yaml")

Share = Annotated[float, Field(ge=0.0, le=1.0)]
Points = Annotated[float, Field(ge=0.0)]
AdapterKey = Literal["food", "food_label", "electronics", "generic"]
ADAPTER_KEYS: tuple[AdapterKey, ...] = ("food", "food_label", "electronics", "generic")


class ConfigError(ValueError):
    """weights.yaml is missing, malformed, or inconsistent."""


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- Authenticity signals -------------------------------------------------------


class SignalConfig(_Frozen):
    label: str
    description: str
    multiplier: Share


class UnverifiedPurchaseSignal(SignalConfig):
    pass


class NewAccountSignal(SignalConfig):
    max_account_age_days: int = Field(gt=0)


class LowReviewHistorySignal(SignalConfig):
    max_reviews: int = Field(ge=0)


class PostingBurstSignal(SignalConfig):
    window_hours: float = Field(gt=0)
    min_reviews: int = Field(ge=2)
    rate_multiple: float = Field(gt=0)


class NearDuplicateSignal(SignalConfig):
    similarity_threshold: Share
    shingle_size: int = Field(ge=2)
    min_cluster_size: int = Field(ge=2)
    min_text_length: int = Field(ge=1)


class RatingSkewSignal(SignalConfig):
    min_reviews: int = Field(ge=2)
    extreme_share_min: Share
    minority_share_min: Share


class IncentivizedSignal(SignalConfig):
    phrases: tuple[str, ...] = Field(min_length=1)


class SingleBrandReviewerSignal(SignalConfig):
    min_reviews: int = Field(ge=1)
    share_threshold: Share


class SignalsConfig(_Frozen):
    unverified_purchase: UnverifiedPurchaseSignal
    new_account: NewAccountSignal
    low_review_history: LowReviewHistorySignal
    posting_burst: PostingBurstSignal
    near_duplicate_text: NearDuplicateSignal
    rating_skew: RatingSkewSignal
    incentivized: IncentivizedSignal
    single_brand_reviewer: SingleBrandReviewerSignal

    def as_mapping(self) -> dict[str, SignalConfig]:
        return {name: getattr(self, name) for name in type(self).model_fields}


class AuthenticityConfig(_Frozen):
    exclusion_threshold: Share
    min_effective_reviews: float = Field(gt=0)
    confidence_k: float = Field(gt=0)
    signals: SignalsConfig


# --- Category adapters ----------------------------------------------------------


class SubScoreConfig(_Frozen):
    label: str
    description: str
    weight: Points


class NutrientRule(_Frozen):
    points_per_unit: Points
    cap: Points
    # A required nutrient with no value makes the sub-score missing. An optional one
    # (only for nutrients that add points) just earns no points, so a blank can lower a
    # score but never raise it.
    required: bool = True


class NovaRules(_Frozen):
    """How TrueScore assigns a NOVA group from an ingredient list when the source has
    none: any ultra-processing marker (word or additive class) gives group 4; else any
    processed-culinary marker gives group 3, or group 2 when every ingredient is one;
    else group 1. Additive ranges are E-number ranges, inclusive."""

    ultra_processed_markers: tuple[str, ...] = Field(min_length=1)
    ultra_processed_additive_ranges: tuple[tuple[int, int], ...]
    processed_markers: tuple[str, ...] = Field(min_length=1)
    processed_additive_ranges: tuple[tuple[int, int], ...]


class FoodParameters(_Frozen):
    additive_risk_penalty: dict[str, Points]
    nova_scores: dict[int, Annotated[float, Field(ge=0, le=100)]]
    nutrient_base: Annotated[float, Field(ge=0, le=100)]
    nutrient_positive: dict[str, NutrientRule]
    nutrient_negative: dict[str, NutrientRule]
    ingredient_position_decay: Annotated[float, Field(gt=0, le=1)]
    ingredient_whole_food_weight: Points
    ingredient_origin_weight: Points
    ingredient_organic_weight: Points
    allergen_statement_scores: dict[str, Annotated[float, Field(ge=0, le=100)]]
    serving_fair_ratio: float = Field(gt=0)
    serving_mismatch_tolerance: Share
    serving_mismatch_penalty: Points

    @model_validator(mode="after")
    def _ingredient_weights_positive(self) -> FoodParameters:
        total = (
            self.ingredient_whole_food_weight
            + self.ingredient_origin_weight
            + self.ingredient_organic_weight
        )
        if total <= 0:
            raise ValueError("ingredient quality weights must sum to more than 0")
        return self


class FoodLabelParameters(_Frozen):
    """The label-only food method: the parts of FoodParameters that label data feeds,
    plus how to count an additive that has no official risk rating."""

    additive_risk_penalty: dict[str, Points]
    unrated_additive_risk: str
    nova_scores: dict[int, Annotated[float, Field(ge=0, le=100)]]
    nutrient_base: Annotated[float, Field(ge=0, le=100)]
    nutrient_positive: dict[str, NutrientRule]
    nutrient_negative: dict[str, NutrientRule]
    nova_from_ingredients: NovaRules

    @model_validator(mode="after")
    def _unrated_tier_exists(self) -> FoodLabelParameters:
        if self.unrated_additive_risk not in self.additive_risk_penalty:
            tiers = ", ".join(sorted(self.additive_risk_penalty))
            raise ValueError(f"unrated_additive_risk must be one of the risk tiers ({tiers})")
        optional_negatives = [name for name, rule in self.nutrient_negative.items() if not rule.required]
        if optional_negatives:
            raise ValueError(
                f"nutrients that subtract points must be required, or a blank would raise the score: {optional_negatives}"
            )
        return self


class ElectronicsParameters(_Frozen):
    tier_scores: dict[str, Annotated[float, Field(ge=0, le=100)]]
    component_weights: dict[str, Points]
    benchmark_full_confidence_sources: int = Field(ge=1)
    material_scores: dict[str, Annotated[float, Field(ge=0, le=100)]]
    repairability_max_index: float = Field(gt=0)
    thermal_phrases: tuple[str, ...] = Field(min_length=1)
    failure_phrases: tuple[str, ...] = Field(min_length=1)
    failure_share_ceiling: Annotated[float, Field(gt=0, le=1)]
    warranty_full_months: float = Field(gt=0)
    warranty_points: Points
    software_update_full_years: float = Field(gt=0)
    software_update_points: Points
    support_full_channels: int = Field(ge=1)
    support_channel_points: Points


class GenericParameters(_Frozen):
    durability_negative_phrases: tuple[str, ...] = Field(min_length=1)
    durability_share_ceiling: Annotated[float, Field(gt=0, le=1)]
    value_positive_phrases: tuple[str, ...] = Field(min_length=1)
    value_negative_phrases: tuple[str, ...] = Field(min_length=1)
    value_min_weighted_mentions: float = Field(gt=0)
    service_resolution_points: Points
    service_response_points: Points
    service_response_ceiling_hours: float = Field(gt=0)


class AdapterConfig(_Frozen):
    expected_sub_scores: ClassVar[tuple[str, ...]] = ()

    label: str
    sub_scores: dict[str, SubScoreConfig]

    @model_validator(mode="after")
    def _check_sub_scores(self) -> AdapterConfig:
        expected = set(self.expected_sub_scores)
        actual = set(self.sub_scores)
        if actual != expected:
            missing = sorted(expected - actual)
            unknown = sorted(actual - expected)
            raise ValueError(f"sub_scores mismatch: missing={missing} unknown={unknown}")
        if sum(item.weight for item in self.sub_scores.values()) <= 0:
            raise ValueError("at least one sub-score weight must be greater than 0")
        return self


class FoodAdapterConfig(AdapterConfig):
    expected_sub_scores: ClassVar[tuple[str, ...]] = (
        "additive_risk",
        "processing_level",
        "nutrient_density",
        "ingredient_quality",
        "allergen_clarity",
        "serving_size_honesty",
        "real_user_score",
    )
    parameters: FoodParameters


class FoodLabelAdapterConfig(AdapterConfig):
    expected_sub_scores: ClassVar[tuple[str, ...]] = (
        "additive_risk",
        "processing_level",
        "nutrient_density",
    )
    parameters: FoodLabelParameters


class ElectronicsAdapterConfig(AdapterConfig):
    expected_sub_scores: ClassVar[tuple[str, ...]] = (
        "component_tier",
        "benchmarks",
        "build_quality",
        "repairability",
        "reliability",
        "warranty_support",
        "real_user_score",
    )
    parameters: ElectronicsParameters


class GenericAdapterConfig(AdapterConfig):
    expected_sub_scores: ClassVar[tuple[str, ...]] = (
        "real_user_score",
        "durability",
        "value_for_money",
        "brand_service",
    )
    parameters: GenericParameters


class AdaptersConfig(_Frozen):
    food: FoodAdapterConfig
    food_label: FoodLabelAdapterConfig
    electronics: ElectronicsAdapterConfig
    generic: GenericAdapterConfig

    def get(self, key: AdapterKey) -> AdapterConfig:
        config: AdapterConfig = getattr(self, key)
        return config


# --- Top level ------------------------------------------------------------------


class BandConfig(_Frozen):
    key: Literal["red", "amber", "green"]
    label: str
    min: int = Field(ge=0, le=100)
    max: int = Field(ge=0, le=100)


class VerdictConfig(_Frozen):
    weak_sub_score_below: Annotated[float, Field(ge=0, le=100)]
    decent_sub_score_from: Annotated[float, Field(ge=0, le=100)]
    mention_excluded_share: Share


class ScoringConfig(_Frozen):
    methodology_version: str = Field(min_length=1)
    bands: tuple[BandConfig, ...]
    verdict: VerdictConfig
    category_adapters: dict[str, AdapterKey]
    source_adapters: dict[str, AdapterKey]
    authenticity: AuthenticityConfig
    adapters: AdaptersConfig
    config_hash: str = ""

    @model_validator(mode="after")
    def _bands_cover_range(self) -> ScoringConfig:
        ordered = sorted(self.bands, key=lambda band: band.min)
        if not ordered or ordered[0].min != 0 or ordered[-1].max != 100:
            raise ValueError("bands must cover 0 to 100")
        for previous, current in zip(ordered, ordered[1:]):
            if current.min != previous.max + 1:
                raise ValueError("bands must be contiguous with no gaps or overlaps")
        for band in ordered:
            if band.min > band.max:
                raise ValueError(f"band {band.key} has min above max")
        return self

    def adapter_key_for(self, category: str, data_source: str | None = None) -> AdapterKey:
        """The method for a product: its data source's method when weights.yaml names
        one, else its category's, else the generic fallback."""
        if data_source is not None and data_source in self.source_adapters:
            return self.source_adapters[data_source]
        return self.category_adapters.get(category, "generic")


def parse_config(text: str) -> ScoringConfig:
    """Parse and validate weights.yaml content. Pure: no file access."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ConfigError(f"weights file is not valid YAML: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError("weights file must contain a mapping at the top level")
    try:
        config = ScoringConfig.model_validate(data)
    except ValidationError as error:
        raise ConfigError(f"weights file failed validation:\n{error}") from error
    canonical = json.dumps(
        config.model_dump(mode="json", exclude={"config_hash"}), sort_keys=True
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]
    return config.model_copy(update={"config_hash": digest})


def load_config(path: Path | str = DEFAULT_WEIGHTS_PATH) -> ScoringConfig:
    """Read and parse a weights file. The only file access in the scoring package."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as error:
        raise ConfigError(f"cannot read weights file {path}: {error}") from error
    return parse_config(text)
