"""Integrity checks run on every extracted statement before loading.

These checks never change data. They produce warnings that are stored with
the import, so the user can see how trustworthy each file was.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from app.etl.money import format_rands
from app.etl.types import ExtractResult, RawTransaction


def daily_balance_breaks(rows: list[RawTransaction]) -> list[date]:
    """Days whose net movement does not reconcile with the running balance.

    Order inside a day can differ between sources, so we check per day:
    there must be a closing balance on that day equal to the previous day's
    closing balance plus the day's net movement.
    """
    by_day: dict[date, list[RawTransaction]] = defaultdict(list)
    for r in rows:
        if r.balance_cents is not None:
            by_day[r.posting_date].append(r)
    breaks: list[date] = []
    prev_close: int | None = None
    for day in sorted(by_day):
        items = by_day[day]
        net = sum(r.amount_cents for r in items)
        balances = {r.balance_cents for r in items}
        if prev_close is None:
            # First day: opening = some balance minus its own amount; accept any consistent option.
            openings = {r.balance_cents - r.amount_cents for r in items}
            candidates = {o + net for o in openings}
            close = next(iter(candidates & balances), items[-1].balance_cents)
        else:
            expected = prev_close + net
            if expected in balances:
                close = expected
            else:
                breaks.append(day)
                close = items[-1].balance_cents
        prev_close = close
    return breaks


def validate_extract(result: ExtractResult) -> list[str]:
    warnings: list[str] = []
    rows = result.rows
    if not rows:
        warnings.append("No transactions found in this file.")
        return warnings
    if any(r.balance_cents is None for r in rows):
        warnings.append("Some rows have no running balance; duplicate detection is weaker for them.")

    breaks = daily_balance_breaks(rows)
    if breaks:
        shown = ", ".join(d.isoformat() for d in breaks[:5])
        more = f" and {len(breaks) - 5} more" if len(breaks) > 5 else ""
        warnings.append(
            f"Running balance does not reconcile on {len(breaks)} day(s): {shown}{more}. "
            "This is usually the bank's own rounding or ordering, but those days are worth a look."
        )

    meta = result.meta
    first, last = rows[0], rows[-1]
    if meta.opening_balance_cents is not None and first.balance_cents is not None:
        opening = first.balance_cents - first.amount_cents
        if opening != meta.opening_balance_cents:
            warnings.append(
                f"Opening balance on the statement ({format_rands(meta.opening_balance_cents)}) "
                f"differs from the transactions ({format_rands(opening)})."
            )
    if (
        meta.closing_balance_cents is not None
        and last.balance_cents is not None
        and last.balance_cents != meta.closing_balance_cents
    ):
        warnings.append(
            f"Closing balance on the statement ({format_rands(meta.closing_balance_cents)}) "
            f"differs from the last transaction ({format_rands(last.balance_cents)})."
        )
    return warnings
