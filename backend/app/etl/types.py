"""Shared data types for the ETL pipeline.

All money is held as integer cents. Floats are never used for money.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum


class SourceType(StrEnum):
    CSV = "csv"
    PDF = "pdf"
    XLSX = "xlsx"


# Higher number = richer, more trusted source. Used when the same
# transaction arrives from two sources: the richer one fills gaps.
SOURCE_RICHNESS = {SourceType.PDF: 1, SourceType.XLSX: 2, SourceType.CSV: 3}


@dataclass
class RawTransaction:
    """One transaction exactly as extracted from a statement, before cleaning."""

    source_row: int  # 1-based row number in the source (for lineage)
    posting_date: date
    description: str
    amount_cents: int  # signed: money in is positive, money out negative
    balance_cents: int | None
    is_fee: bool = False
    transaction_at: datetime | None = None
    original_description: str | None = None
    bank_parent_category: str | None = None
    bank_category: str | None = None


@dataclass
class StatementMeta:
    bank: str
    source_type: SourceType
    account_number: str | None
    account_holder: str | None = None
    currency: str = "ZAR"
    period_start: date | None = None
    period_end: date | None = None
    opening_balance_cents: int | None = None
    closing_balance_cents: int | None = None


@dataclass
class ExtractResult:
    meta: StatementMeta
    rows: list[RawTransaction]
    skipped_rows: int = 0  # rows with no money movement (e.g. card validation enquiries)
    warnings: list[str] = field(default_factory=list)


@dataclass
class CleanTransaction:
    """A validated, standardised transaction ready to be loaded."""

    fingerprint: str
    source_row: int
    posting_date: date
    transaction_at: datetime | None
    description: str
    original_description: str | None
    normalized_description: str
    merchant: str | None
    amount_cents: int
    balance_cents: int | None
    direction: str  # "in" | "out"
    is_fee: bool
    tx_type: str
    bank_parent_category: str | None
    bank_category: str | None
    is_internal_transfer: bool
    needs_review: bool
    review_reasons: list[str] = field(default_factory=list)
    category: str | None = None
    category_confidence: float | None = None
