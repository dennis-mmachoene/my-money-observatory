"""Account balances, as printed on your statements.

The balance after each transaction comes from the statement itself. When several
transactions share a day and have no time, the order of the rows is not reliable, so
the end-of-day balance is found by following the chain instead: each row's balance
minus its amount is the balance before it, and the day ends on the row that no
other row of that day started from.
"""

from __future__ import annotations

import pandas as pd


def last_balance(day: pd.DataFrame) -> int | None:
    """The balance at the end of one day."""
    rows = day.dropna(subset=["balance_cents"])
    if rows.empty:
        return None
    starts = set((rows["balance_cents"] - rows["amount_cents"]).astype("int64"))
    ends = rows[~rows["balance_cents"].astype("int64").isin(starts)]
    pick = ends if len(ends) == 1 else rows.sort_values(["transaction_at"], na_position="first")
    return int(pick["balance_cents"].iloc[-1])


def account_balances(df: pd.DataFrame, accounts: dict[str, str], months: int = 12) -> list[dict]:
    """Per account: the newest balance, its date, and the balance at each month end (oldest first)."""
    out = []
    if df.empty:
        return out
    data = df.assign(account=df["account_id"].astype(object).fillna("main"))
    for account, rows in data.groupby("account"):
        latest_day = rows["posting_date"].max()
        latest = last_balance(rows[rows["posting_date"] == latest_day])
        if latest is None:
            continue
        month_end = []
        for month, part in rows.groupby("month"):
            value = last_balance(part[part["posting_date"] == part["posting_date"].max()])
            if value is not None:
                month_end.append((month, value))
        out.append(
            {
                "account": accounts.get(str(account), "Your account"),
                "balance": latest,
                "as_of": latest_day.date().isoformat(),
                "month_end": month_end[-months:],
            }
        )
    return out
