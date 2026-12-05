"""Extractor for Capitec 'account_statement_*.csv' exports.

Header (as exported by Capitec):
Nr,Account,Posting Date,Transaction Date,Description,Original Description,
Parent Category,Category,Money In,Money Out,Fee,Balance

Notes learned from real exports:
- Fees are separate rows (only the Fee column is filled).
- Some rows carry no money at all (card validation enquiries). They are skipped.
- Pending card transactions appear at the end as "(Pending) ..." with no
  balance. They are not posted yet, so they are left out.
- Capitec caps an export at 2000 rows, so a file can end well before the
  period printed in its name. We warn when that happens.
"""

from __future__ import annotations

import csv
import io
import logging
from datetime import date, datetime

from app.etl.money import MoneyParseError, to_cents
from app.etl.types import ExtractResult, RawTransaction, SourceType, StatementMeta

log = logging.getLogger(__name__)

EXPECTED_HEADER = [
    "Nr",
    "Account",
    "Posting Date",
    "Transaction Date",
    "Description",
    "Original Description",
    "Parent Category",
    "Category",
    "Money In",
    "Money Out",
    "Fee",
    "Balance",
]
CAPITEC_EXPORT_ROW_CAP = 2000


class CsvFormatError(ValueError):
    pass


def looks_like_capitec_csv(text: str) -> bool:
    first = text.lstrip("﻿").splitlines()[0] if text else ""
    return [c.strip() for c in first.split(",")] == EXPECTED_HEADER


def _parse_date(value: str) -> date:
    return datetime.strptime(value.strip(), "%Y-%m-%d").date()


def _parse_datetime(value: str) -> datetime | None:
    value = (value or "").strip()
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def extract_capitec_csv(data: bytes) -> ExtractResult:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CsvFormatError("File is not UTF-8 text") from exc
    if not looks_like_capitec_csv(text):
        raise CsvFormatError("Header does not match a Capitec CSV export")

    reader = csv.DictReader(io.StringIO(text))
    rows: list[RawTransaction] = []
    warnings: list[str] = []
    skipped = 0
    pending = 0
    accounts: set[str] = set()
    total_rows = 0

    for line_no, rec in enumerate(reader, start=2):
        total_rows += 1
        try:
            money_in = to_cents(rec["Money In"])
            money_out = to_cents(rec["Money Out"])
            fee = to_cents(rec["Fee"])
            balance = to_cents(rec["Balance"])
        except MoneyParseError as exc:
            warnings.append(f"Row {line_no}: {exc}; row skipped")
            skipped += 1
            continue

        if rec["Description"].strip().lower().startswith("(pending)"):
            # Not posted yet: no balance, and it will reappear once it clears.
            pending += 1
            continue

        filled = [v for v in (money_in, money_out, fee) if v is not None]
        if not filled:
            skipped += 1
            continue
        if len(filled) > 1:
            # Never seen in Capitec exports; keep the data but flag it.
            warnings.append(f"Row {line_no}: more than one amount column filled; summed")
        amount = sum(filled)
        try:
            posting = _parse_date(rec["Posting Date"])
        except ValueError:
            warnings.append(f"Row {line_no}: bad posting date {rec['Posting Date']!r}; row skipped")
            skipped += 1
            continue

        accounts.add(rec["Account"].strip())
        rows.append(
            RawTransaction(
                source_row=line_no,
                posting_date=posting,
                transaction_at=_parse_datetime(rec["Transaction Date"]),
                description=" ".join(rec["Description"].split()),
                original_description=" ".join((rec["Original Description"] or "").split()) or None,
                amount_cents=amount,
                balance_cents=balance,
                is_fee=fee is not None and money_in is None and money_out is None,
                bank_parent_category=(rec["Parent Category"] or "").strip() or None,
                bank_category=(rec["Category"] or "").strip() or None,
            )
        )

    if pending:
        warnings.append(
            f"{pending} pending card transaction(s) were left out. "
            "They will be imported from a later statement once they clear."
        )
    if len(accounts) > 1:
        raise CsvFormatError(f"File mixes several accounts: {sorted(accounts)}")
    if total_rows >= CAPITEC_EXPORT_ROW_CAP:
        last = rows[-1].posting_date.isoformat() if rows else "unknown"
        warnings.append(
            f"This export has {total_rows} rows, which is Capitec's export limit. "
            f"It stops at {last}, so later transactions are missing from this file. "
            "Export a shorter period or upload the PDF statement to fill the gap."
        )

    meta = StatementMeta(
        bank="capitec",
        source_type=SourceType.CSV,
        account_number=next(iter(accounts)) if accounts else None,
        period_start=min((r.posting_date for r in rows), default=None),
        period_end=max((r.posting_date for r in rows), default=None),
    )
    log.info("Capitec CSV: %d rows extracted, %d skipped", len(rows), skipped)
    return ExtractResult(meta=meta, rows=rows, skipped_rows=skipped, warnings=warnings)
