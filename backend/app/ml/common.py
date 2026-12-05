"""Shared helpers for the ML package: minimum data rules and result envelopes."""

from __future__ import annotations

from dataclasses import dataclass

from app.etl.money import format_rands


@dataclass(frozen=True)
class Minimums:
    """The least data each model needs before it is allowed to run.

    These are deliberately conservative. A model trained on too little data
    produces confident-looking nonsense, which is worse than no answer.
    """

    classifier_rows: int = 200  # labelled transactions
    classifier_per_class: int = 5  # examples of a category before it can be learned
    classifier_classes: int = 3
    isolation_forest_rows: int = 200  # outflows
    robust_z_rows: int = 8  # outflows in one category
    recurring_occurrences: int = 3
    forecast_months: int = 12  # complete months
    seasonal_months: int = 36  # three full years before modelling seasons
    cluster_months: int = 12
    trend_months: int = 6


MIN = Minimums()


def unavailable(method: str, reason: str, needed: str | None = None) -> dict:
    """The standard answer when a model cannot run yet."""
    return {
        "available": False,
        "method": method,
        "reason": reason,
        "needed": needed,
        "explanation": reason + (f" {needed}" if needed else ""),
    }


def rands(cents: int | float) -> str:
    return format_rands(int(round(cents)))
