"""NOVA processing group from an ingredient list, for products whose source has none.

Pure and deterministic, so anyone can check why a product got its group: the rules
(marker words and E-number ranges) live in weights.yaml, and the result names the
markers that decided it. It follows the NOVA definitions as Open Food Facts applies
them: ingredients and additive classes found only in industrial formulations mark
group 4; added salt, sugar, oils and similar culinary ingredients mark group 3; a
product made only of culinary ingredients is group 2; anything else is group 1.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache

from app.scoring.config import NovaRules
from app.scoring.text import PhraseMatcher

_E_NUMBER = re.compile(r"^E(\d{3,4})", re.IGNORECASE)


@dataclass(frozen=True)
class NovaClassification:
    group: int
    # The marker words and additive codes that decided the group (none for group 1).
    markers: tuple[str, ...]


@lru_cache(maxsize=16)
def _matcher(phrases: tuple[str, ...]) -> PhraseMatcher:
    return PhraseMatcher(phrases)


def split_ingredients(text: str) -> list[str]:
    """Top-level ingredients: split on commas and semicolons outside brackets."""
    parts: list[str] = []
    depth = 0
    current: list[str] = []
    for char in text:
        if char in "([{":
            depth += 1
        elif char in ")]}" and depth:
            depth -= 1
        if char in ",;" and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    cleaned = [part.strip().strip(".").strip() for part in parts]
    return [part for part in cleaned if part]


def e_number(code: str) -> int | None:
    match = _E_NUMBER.match(code.strip())
    return int(match.group(1)) if match else None


def _in_ranges(code: str, ranges: Sequence[tuple[int, int]]) -> bool:
    number = e_number(code)
    return number is not None and any(low <= number <= high for low, high in ranges)


def classify_nova(
    ingredients_text: str, additive_codes: Sequence[str], rules: NovaRules
) -> NovaClassification | None:
    """The NOVA group for an ingredient list, or None when the list is empty."""
    ingredients = split_ingredients(ingredients_text)
    if not ingredients:
        return None
    ultra = _matcher(rules.ultra_processed_markers).found(ingredients_text)
    ultra += [code for code in additive_codes if _in_ranges(code, rules.ultra_processed_additive_ranges)]
    if ultra:
        return NovaClassification(4, tuple(dict.fromkeys(ultra)))
    culinary = _matcher(rules.processed_markers)
    processed = culinary.found(ingredients_text)
    processed_additives = [code for code in additive_codes if _in_ranges(code, rules.processed_additive_ranges)]
    if processed or processed_additives:
        if not processed_additives and all(culinary.matches(item) for item in ingredients):
            return NovaClassification(2, tuple(processed))
        return NovaClassification(3, tuple(dict.fromkeys(processed + processed_additives)))
    return NovaClassification(1, ())
