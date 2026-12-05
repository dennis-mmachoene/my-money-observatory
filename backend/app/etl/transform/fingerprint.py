"""Stable transaction fingerprints for deduplication.

A Capitec transaction is identified by:
    account + posting date + signed amount (cents) + running balance (cents)

The running balance after a transaction makes the key effectively unique,
and it is identical in the CSV export and in the PDF statement (once the PDF's
inline fee is split out, see capitec_pdf.py). The description is deliberately
NOT part of the key, because the CSV and PDF word the same transaction
differently.

Rare case: the same key can appear twice legitimately, e.g. a prepaid purchase,
its reversal and a repeat purchase on one day end on the same balance. An
occurrence counter (0, 1, 2...) in source order keeps those apart, and it is
stable because every statement lists the rows in the same order.

When a bank provides no running balance we fall back to the normalised
description, which is weaker; such rows also get duplicate checks downstream.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from datetime import date


def account_key(bank: str, account_number: str) -> str:
    """One-way key for an account so raw account numbers never enter fingerprints."""
    return hashlib.sha256(f"{bank.lower()}:{account_number.strip()}".encode()).hexdigest()[:24]


def base_key(
    acct_key: str, posting_date: date, amount_cents: int, balance_cents: int | None, normalized_description: str
) -> str:
    if balance_cents is not None:
        return f"{acct_key}|{posting_date.isoformat()}|{amount_cents}|{balance_cents}"
    return f"{acct_key}|{posting_date.isoformat()}|{amount_cents}|nobal|{normalized_description}"


class FingerprintFactory:
    """Creates fingerprints for rows of ONE statement, in source order."""

    def __init__(self) -> None:
        self._seen: Counter[str] = Counter()

    def make(self, key: str) -> str:
        occurrence = self._seen[key]
        self._seen[key] += 1
        return hashlib.sha256(f"{key}#{occurrence}".encode()).hexdigest()
