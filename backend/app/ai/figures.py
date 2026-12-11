"""Checking the amounts and percentages in an answer against what the tools found.

What this check can and cannot say: an amount "passes" when the same figure, with the same sign,
appears in a tool result for this answer (or in the last few answers). It does not prove the figure
is used for the right thing, so the screen says "found in your data", never "correct".

Amounts are recognised in the ways people write them: R1 234.56, R1,234.56, R1 234,56, -R400,
R5k, R1.2 million and 9 999 rand. Shortened forms (R5k) pass when a known figure rounds to them.
Percentages pass when a tool gave the same percentage. Amounts the person typed in the question do
not count as found: they are not data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_NUM = r"\d{1,3}(?:[  ,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
_SCALE = r"(?:\s?(k|m|bn|thousand|million|billion)\b)?"
# R-prefixed: R1 234.56, -R400, R 500, R5k, R1.2 million
_RAND_PREFIX = re.compile(rf"(?<![\w.])(-|−)?R ?({_NUM}){_SCALE}(?!\d)", re.IGNORECASE)
# Number then the word rand: 9 999 rand, 2.5 million rands
_RAND_WORD = re.compile(rf"(?<![\w.])(-|−)?({_NUM}){_SCALE}\s?rands?\b", re.IGNORECASE)
_PERCENT = re.compile(r"(?<![\w.])(-|−)?(\d+(?:[.,]\d+)?)\s?%")
_PCT_KEY = re.compile(r'"[a-z_]*(?:pct|percent)[a-z_]*":\s*(-?\d+(?:\.\d+)?)')

_SCALES = {"k": 1_000, "thousand": 1_000, "m": 1_000_000, "million": 1_000_000, "bn": 10**9, "billion": 10**9}


@dataclass(frozen=True)
class Amount:
    text: str  # as written
    cents: int  # signed
    tolerance: int  # in cents: how far a known figure may be and still round to what was written
    signed: bool  # written with a minus sign


def _number(raw: str) -> tuple[float, int]:
    """'1 234,56' -> (1234.56, 2 decimals). A comma before exactly 1-2 digits at the end is a decimal comma."""
    body = raw.replace(" ", " ")
    m = re.search(r"[.,](\d{1,2})$", body)
    decimals = 0
    if m:
        decimals = len(m.group(1))
        body = body[: m.start()].replace(",", "").replace(" ", "") + "." + m.group(1)
    else:
        body = body.replace(",", "").replace(" ", "")
    return float(body), decimals


def _amount(match: re.Match[str]) -> Amount:
    sign, raw, scale = match.group(1), match.group(2), match.group(3)
    value, decimals = _number(raw)
    factor = _SCALES.get((scale or "").lower(), 1)
    cents = round(value * factor * 100)
    # Half of the last written digit: R5k covers R4 500 to R5 500; R1 240 covers R1 239.50 to R1 240.50.
    tolerance = round(factor * 100 * 10 ** (-decimals) / 2) if factor > 1 or decimals < 2 else 0
    if sign:
        cents = -cents
    return Amount(match.group(0).strip(), cents, tolerance, bool(sign))


def amounts(text: str) -> list[Amount]:
    found = [_amount(m) for m in _RAND_PREFIX.finditer(text)]
    found += [_amount(m) for m in _RAND_WORD.finditer(text)]
    return found


def percentages(text: str) -> list[tuple[str, float, float]]:
    """(as written, value, tolerance) for each percentage."""
    out = []
    for m in _PERCENT.finditer(text):
        value, decimals = _number(m.group(2))
        if m.group(1):
            value = -value
        out.append((m.group(0).strip(), value, 0.5 * 10 ** (-decimals)))
    return out


def collect(tool_text: str) -> set[str]:
    """Figures in a tool's JSON result, kept as text so they can be stored with the answer."""
    found = {a.text for a in amounts(tool_text)}
    found |= {f"{p}%" for p in _PCT_KEY.findall(tool_text)}
    found |= {p[0].replace(" ", "") for p in percentages(tool_text)}
    return found


def verify(answer: str, known: set[str]) -> list[str]:
    """Amounts and percentages in the answer that no tool gave, as written. Empty means all were found."""
    known_cents = [a.cents for k in known for a in amounts(k)]
    known_pct = [v for k in known for _, v, _ in percentages(k)]
    missing: list[str] = []

    for a in amounts(answer):
        if a.signed:
            ok = any(abs(k - a.cents) <= a.tolerance for k in known_cents)
        else:
            # Prose rarely writes a sign ("you spent R400" for -R400), so the size has to match.
            ok = any(abs(abs(k) - a.cents) <= a.tolerance for k in known_cents)
        if not ok and a.text not in missing:
            missing.append(a.text)

    for text, value, tol in percentages(answer):
        if value < 0:
            ok = any(abs(k - value) <= tol + 1e-9 for k in known_pct)
        else:
            ok = any(abs(abs(k) - value) <= tol + 1e-9 for k in known_pct)
        if not ok and text not in missing:
            missing.append(text)
    return missing
