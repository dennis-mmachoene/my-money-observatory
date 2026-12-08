"""Money parsing helpers. Converts South African statement amounts to integer cents."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

_CLEAN_RE = re.compile(r"[R\s ,]")


_PLAIN_RE = re.compile(r"\d+(?:\.\d+)?|\.\d+")


class MoneyParseError(ValueError):
    pass


def to_cents(value: str | float | int | None) -> int | None:
    """Parse '1 240.00', '-R1 240.00', '-30.00', 1240.5 into cents.

    Returns None for empty values. Raises MoneyParseError for garbage.
    South African statements use a space (or no-break space) as the
    thousands separator and a dot for decimals.
    """
    if value is None:
        return None
    if isinstance(value, float):
        if value != value:  # NaN
            return None
        value = repr(value)
    text = str(value).strip()
    if not text:
        return None
    negative = text.startswith("-") or (text.startswith("(") and text.endswith(")"))
    text = text.strip("()").lstrip("-")
    text = _CLEAN_RE.sub("", text)
    if not text:
        return None
    # Plain digits with an optional decimal part only: no "NaN", "Infinity" or "1e5".
    if not _PLAIN_RE.fullmatch(text):
        raise MoneyParseError(f"Not a money value: {value!r}")
    try:
        amount = Decimal(text)
    except (InvalidOperation, ArithmeticError) as exc:
        raise MoneyParseError(f"Not a money value: {value!r}") from exc
    cents = int((amount * 100).quantize(Decimal("1")))
    return -cents if negative else cents


def format_rands(cents: int) -> str:
    """Format cents as South African rands, e.g. -123456 -> '-R1 234.56'."""
    sign = "-" if cents < 0 else ""
    rands, rem = divmod(abs(cents), 100)
    whole = f"{rands:,}".replace(",", " ")
    return f"{sign}R{whole}.{rem:02d}"
