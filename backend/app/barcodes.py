"""Barcode helpers shared by lookups and the API."""

from __future__ import annotations

MIN_LENGTH = 8
MAX_LENGTH = 14


def normalize_barcode(raw: str) -> str | None:
    """The barcode as digits, or None when it cannot be a retail barcode (EAN-8,
    UPC-A, EAN-13 or GTIN-14)."""
    code = raw.strip()
    if not code.isdigit() or not MIN_LENGTH <= len(code) <= MAX_LENGTH:
        return None
    return code


def barcode_variants(code: str) -> tuple[str, ...]:
    """The forms one product's barcode can arrive in. Phones often read a 12-digit
    UPC-A as the 13-digit EAN-13 with a leading 0, and databases store either."""
    if len(code) == 12 and code.isdigit():
        return (code, "0" + code)
    if len(code) == 13 and code.startswith("0") and code.isdigit():
        return (code, code[1:])
    return (code,)
