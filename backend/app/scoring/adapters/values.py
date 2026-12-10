"""Defensive readers for attribute values that arrive as untyped JSON."""

from __future__ import annotations

from typing import Any


def number(value: Any) -> float | None:
    """A real number, or None for anything else (bools, strings, null)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)
