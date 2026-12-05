"""Builds analysis DataFrames directly, without going through the database."""

from __future__ import annotations

import pandas as pd

from app.analytics.frame import COLUMNS, prepare


def frame(rows: list[tuple]) -> pd.DataFrame:
    """rows: (date 'YYYY-MM-DD', description, amount_rands, category, tx_type[, merchant])"""
    records = []
    balance = 0
    for i, r in enumerate(rows):
        day, desc, rands, category, tx_type = r[:5]
        merchant = r[5] if len(r) > 5 else desc
        cents = int(round(rands * 100))
        balance += cents
        records.append(
            {
                "id": str(i),
                "posting_date": day,
                "transaction_at": None,
                "description": desc,
                "merchant": merchant,
                "amount_cents": cents,
                "balance_cents": balance,
                "tx_type": tx_type,
                "category": category,
                "is_fee": category == "bank_fees",
                "is_internal_transfer": category == "internal_transfer",
            }
        )
    return prepare(pd.DataFrame(records, columns=COLUMNS))


def month_of_life(month: str, salary=20000, groceries=3000, takeaways=1000, extra=()) -> list[tuple]:
    """A simple, realistic month: salary on the 25th of the previous pattern, spending through the month."""
    return [
        (f"{month}-01", "Pick n Pay", -groceries / 2, "groceries", "card_purchase", "Pick n Pay"),
        (f"{month}-03", "KFC", -takeaways / 2, "takeaways", "card_purchase", "KFC"),
        (f"{month}-05", "Netflix", -99, "subscriptions", "recurring_card", "Netflix"),
        (f"{month}-05", "Bolt", -40, "ride_hailing", "recurring_card", "Bolt"),
        (f"{month}-10", "ATM Cash Withdrawal", -200, "cash", "atm_withdrawal", "ATM"),
        (f"{month}-10", "ATM Cash Withdrawal Fee", -10, "bank_fees", "fee", None),
        (f"{month}-15", "Pick n Pay", -groceries / 2, "groceries", "card_purchase", "Pick n Pay"),
        (f"{month}-20", "Transfer to savings", -1000, "internal_transfer", "own_account_transfer", None),
        (f"{month}-25", "Salary", salary, "salary", "incoming_payment", "Employer"),
        (f"{month}-26", "KFC", -takeaways / 2, "takeaways", "card_purchase", "KFC"),
        *extra,
    ]
