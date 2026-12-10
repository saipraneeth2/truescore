"""Nutrition-label rules shared by the label data sources (Open Food Facts, label photos).

Only rules that follow from the label itself, never estimates: a nutrient that is part
of a total that is 0 g must be 0 g too.
"""

from __future__ import annotations

from collections.abc import Mapping

# Sub-nutrients that a 0 g total forces to 0 g: (total, parts, reason shown to users).
ZERO_RULES: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("fat", ("saturated_fat_g",), "total fat is 0 g"),
    ("carbohydrate", ("sugars_g", "fiber_g"), "total carbohydrate is 0 g"),
)


def apply_logical_zeros(
    nutrition: Mapping[str, float], totals: Mapping[str, float | None]
) -> tuple[dict[str, float], dict[str, str]]:
    """The nutrition values with blank parts of a 0 g total filled in as 0, and why.

    ``totals`` holds "fat" and "carbohydrate" in grams per 100 g, or None when unknown.
    A value the source does have is never changed.
    """
    filled = dict(nutrition)
    reasons: dict[str, str] = {}
    for total, parts, reason in ZERO_RULES:
        if totals.get(total) != 0:
            continue
        for part in parts:
            if part not in filled:
                filled[part] = 0.0
                reasons[part] = reason
    return filled, reasons
