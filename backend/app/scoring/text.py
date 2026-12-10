"""Text helpers shared by the authenticity filter and the review-mining sub-scores."""

from __future__ import annotations

import re
from collections.abc import Iterable

_APOSTROPHES = re.compile(r"['’‘`]")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalize_text(text: str) -> str:
    """Lowercase, drop apostrophes ("won't" -> "wont"), turn other punctuation into
    single spaces. Phrases and review text go through the same function so they match."""
    lowered = _APOSTROPHES.sub("", text.lower())
    return _NON_ALNUM.sub(" ", lowered).strip()


def shingles(text: str, size: int) -> frozenset[str]:
    """Character shingles of the normalized text."""
    normalized = normalize_text(text)
    if len(normalized) <= size:
        return frozenset({normalized}) if normalized else frozenset()
    return frozenset(normalized[i : i + size] for i in range(len(normalized) - size + 1))


def jaccard(left: frozenset[str], right: frozenset[str]) -> float:
    if not left and not right:
        return 0.0
    return len(left & right) / len(left | right)


class PhraseMatcher:
    """Whole-word, case-insensitive matching of a fixed phrase list."""

    def __init__(self, phrases: Iterable[str]) -> None:
        normalized = sorted(
            {normalize_text(phrase) for phrase in phrases if normalize_text(phrase)},
            key=len,
            reverse=True,
        )
        if not normalized:
            raise ValueError("PhraseMatcher needs at least one non-empty phrase")
        alternation = "|".join(re.escape(phrase) for phrase in normalized)
        self._pattern = re.compile(rf"\b(?:{alternation})\b")

    def matches(self, text: str) -> bool:
        return self._pattern.search(normalize_text(text)) is not None

    def found(self, text: str) -> list[str]:
        """Each distinct phrase that occurs in the text, in order of first appearance."""
        return list(dict.fromkeys(self._pattern.findall(normalize_text(text))))

    def strip(self, text: str) -> str:
        """Normalized text with every match removed, so a negative phrase such as
        "not worth it" cannot also count as the positive phrase "worth it"."""
        return self._pattern.sub(" ", normalize_text(text))
