"""Electronics adapter: component tier, independent benchmarks, build materials,
repairability, thermal and failure reports mined from weighted reviews, warranty and
support terms, and the authenticity-weighted Real User Score.

Expected product attributes:
    components: {chipset|panel|battery_cell|storage: flagship|upper_mid|mid|entry}
    benchmarks: [{source, metric, percentile: 0-100}]
    build_materials: {part: material}
    repairability_index: 0-10
    warranty_months, software_update_years, support_channels: [str]
"""

from __future__ import annotations

from collections.abc import Mapping

from app.scoring.adapters.base import (
    Measurement,
    combine,
    describe_missing,
    field_sources,
    real_user_measurement,
    review_failure_measurement,
    unique,
)
from app.scoring.adapters.values import number
from app.scoring.config import ElectronicsAdapterConfig
from app.scoring.text import PhraseMatcher
from app.scoring.types import AdapterProduct, AdapterResult, ProductInput


class ElectronicsAdapter:
    key = "electronics"
    uses_reviews = True

    def __init__(self, config: ElectronicsAdapterConfig) -> None:
        self.config = config
        self.label = config.label
        self.params = config.parameters
        self._problem_matcher = PhraseMatcher(
            (*self.params.thermal_phrases, *self.params.failure_phrases)
        )

    def score_product(self, product: AdapterProduct) -> AdapterResult:
        item = product.product
        measurements = {
            "component_tier": self._component_tier(item),
            "benchmarks": self._benchmarks(item),
            "build_quality": self._build_quality(item),
            "repairability": self._repairability(item),
            "reliability": review_failure_measurement(
                product,
                self._problem_matcher,
                self.params.failure_share_ceiling,
                "overheating or hardware failure",
            ),
            "warranty_support": self._warranty_support(item),
            "real_user_score": real_user_measurement(product),
        }
        return combine(
            self.config.sub_scores, ElectronicsAdapterConfig.expected_sub_scores, measurements
        )

    def _component_tier(self, item: ProductInput) -> Measurement:
        sources = field_sources(item, "components")
        components = item.attributes.get("components")
        weights = self.params.component_weights
        tiers = self.params.tier_scores
        if not isinstance(components, Mapping):
            return Measurement.missing(["components"], describe_missing(["components"]), sources)
        counted = {name: tier for name, tier in components.items() if name in weights}
        if not counted:
            return Measurement.missing(["components"], describe_missing(["components"]), sources)
        missing = [
            f"components.{name}"
            for name, tier in counted.items()
            if not isinstance(tier, str) or tier not in tiers
        ]
        if missing:
            return Measurement.missing(missing, describe_missing(missing), sources)
        total_weight = sum(weights[name] for name in counted)
        if total_weight <= 0:
            return Measurement.missing(["components"], describe_missing(["components"]), sources)
        score = sum(tiers[str(tier)] * weights[name] for name, tier in counted.items()) / total_weight
        detail = ", ".join(f"{name.replace('_', ' ')}: {str(tier).replace('_', '-')}" for name, tier in counted.items())
        return Measurement(score, 1.0, sources, (), detail[0].upper() + detail[1:] + ".")

    def _benchmarks(self, item: ProductInput) -> Measurement:
        benchmarks = item.attributes.get("benchmarks")
        listed_sources = field_sources(item, "benchmarks")
        if not isinstance(benchmarks, list) or not benchmarks:
            return Measurement.missing(["benchmarks"], describe_missing(["benchmarks"]), listed_sources)
        percentiles: list[float] = []
        labs: list[str] = []
        missing: list[str] = []
        for index, entry in enumerate(benchmarks):
            value = number(entry.get("percentile")) if isinstance(entry, Mapping) else None
            lab = entry.get("source") if isinstance(entry, Mapping) else None
            if value is None or not 0 <= value <= 100 or not isinstance(lab, str):
                missing.append(f"benchmarks[{index}]")
                continue
            percentiles.append(value)
            labs.append(lab)
        if missing:
            return Measurement.missing(missing, describe_missing(missing), listed_sources)
        distinct_labs = unique(labs)
        confidence = min(1.0, len(distinct_labs) / self.params.benchmark_full_confidence_sources)
        score = sum(percentiles) / len(percentiles)
        detail = (
            f"Mean percentile {score:.0f} across {len(percentiles)} results "
            f"from {len(distinct_labs)} independent lab{'s' if len(distinct_labs) != 1 else ''}."
        )
        return Measurement(score, confidence, unique((*distinct_labs, *listed_sources)), (), detail)

    def _build_quality(self, item: ProductInput) -> Measurement:
        sources = field_sources(item, "build_materials")
        materials = item.attributes.get("build_materials")
        scores = self.params.material_scores
        if not isinstance(materials, Mapping) or not materials:
            return Measurement.missing(["build_materials"], describe_missing(["build_materials"]), sources)
        missing = [
            f"build_materials.{part}"
            for part, material in materials.items()
            if not isinstance(material, str) or material not in scores
        ]
        if missing:
            return Measurement.missing(missing, describe_missing(missing), sources)
        score = sum(scores[str(material)] for material in materials.values()) / len(materials)
        detail = ", ".join(f"{part}: {str(material).replace('_', ' ')}" for part, material in materials.items())
        return Measurement(score, 1.0, sources, (), detail[0].upper() + detail[1:] + ".")

    def _repairability(self, item: ProductInput) -> Measurement:
        sources = field_sources(item, "repairability_index")
        index = number(item.attributes.get("repairability_index"))
        maximum = self.params.repairability_max_index
        if index is None or not 0 <= index <= maximum:
            return Measurement.missing(
                ["repairability_index"], describe_missing(["repairability_index"]), sources
            )
        return Measurement(
            100.0 * index / maximum, 1.0, sources, (), f"Repairability index {index:g} of {maximum:g}."
        )

    def _warranty_support(self, item: ProductInput) -> Measurement:
        sources = field_sources(item, "warranty_months", "software_update_years", "support_channels")
        months = number(item.attributes.get("warranty_months"))
        years = number(item.attributes.get("software_update_years"))
        channels = item.attributes.get("support_channels")
        missing = [
            name
            for name, ok in (
                ("warranty_months", months is not None and months >= 0),
                ("software_update_years", years is not None and years >= 0),
                ("support_channels", isinstance(channels, list)),
            )
            if not ok
        ]
        if missing or months is None or years is None or not isinstance(channels, list):
            return Measurement.missing(missing, describe_missing(missing), sources)
        params = self.params
        earned = (
            params.warranty_points * min(1.0, months / params.warranty_full_months)
            + params.software_update_points * min(1.0, years / params.software_update_full_years)
            + params.support_channel_points * min(1.0, len(channels) / params.support_full_channels)
        )
        possible = params.warranty_points + params.software_update_points + params.support_channel_points
        score = 100.0 * earned / possible if possible > 0 else 0.0
        channel_text = ", ".join(str(channel) for channel in channels) or "none"
        year_word = "year" if years == 1 else "years"
        detail = (
            f"{months:g}-month warranty, {years:g} {year_word} of software updates, "
            f"support via {channel_text}."
        )
        return Measurement(score, 1.0, sources, (), detail)
