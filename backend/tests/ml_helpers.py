"""Synthetic long histories for ML tests. Seeded, so results are repeatable."""

from __future__ import annotations

import random

import pandas as pd

from tests.analytics_helpers import frame
from tests.helpers import ACCOUNT, capitec_csv


def months(start: str, n: int) -> list[str]:
    p = pd.Period(start, "M")
    return [str(p + i) for i in range(n)]


def history(n: int = 18, start: str = "2024-01", seed: int = 1, spend_growth: float = 0.0, extra=()) -> pd.DataFrame:
    """A DataFrame of n full months plus one partial month, with realistic noise.

    spend_growth: extra rands of grocery spending added per month (for trend tests).
    """
    rng = random.Random(seed)
    rows = []
    for i, m in enumerate(months(start, n)):
        for day in (2, 9, 16, 23):
            rows.append(
                (
                    f"{m}-{day:02d}",
                    "Pick n Pay",
                    -round(rng.uniform(300, 700) + spend_growth * i / 4, 2),
                    "groceries",
                    "card_purchase",
                    "Pick n Pay",
                )
            )
        rows += [
            (f"{m}-04", "KFC", -round(rng.uniform(60, 140), 2), "takeaways", "card_purchase", "KFC"),
            (f"{m}-18", "KFC", -round(rng.uniform(60, 140), 2), "takeaways", "card_purchase", "KFC"),
            (f"{m}-05", "Netflix", -99.0, "subscriptions", "recurring_card", "Netflix"),
            (f"{m}-07", "Bolt", -round(rng.uniform(40, 90), 2), "ride_hailing", "card_purchase", "Bolt"),
            (f"{m}-10", "ATM Cash Withdrawal", -round(rng.choice([200, 300, 400]), 2), "cash", "atm_withdrawal", "ATM"),
            (f"{m}-10", "ATM Cash Withdrawal Fee", -10.0, "bank_fees", "fee", None),
            (f"{m}-01", "Medical Aid", -995.0, "medical_aid", "debit_order", "Medical Aid"),
            (f"{m}-25", "Salary", round(rng.uniform(19500, 20500), 2), "salary", "incoming_payment", "Employer"),
        ]
    last = str(pd.Period(start, "M") + n)
    rows.append((f"{last}-02", "Pick n Pay", -400.0, "groceries", "card_purchase", "Pick n Pay"))
    rows += list(extra)
    rows.sort(key=lambda r: r[0])
    return frame(rows)


def long_history_csv(n: int = 18, seed: int = 7, big_grocery_month: int | None = None) -> bytes:
    """A Capitec CSV with n months that the real ETL and rules categorise.

    Each month also has two payments at "Zandi Spaza", a shop no rule knows,
    so they come out uncategorised with low confidence: the classifier test
    corrects some of them and checks the model learns the rest.
    """
    rng = random.Random(seed)
    entries: list[tuple] = []

    def add(day: str, desc: str, parent: str, cat: str, amount: float, fee: bool = False):
        entries.append((day, len(entries), desc, parent, cat, amount, fee))

    for i, m in enumerate(months("2024-01", n)):
        add(
            f"{m}-01",
            "Payment Received: Acme Payroll Transfer",
            "Other Income",
            "Wage",
            round(rng.uniform(19000, 21000), 2),
        )
        for day in (3, 10, 17, 24):
            amount = 5000.0 if (big_grocery_month == i and day == 17) else round(rng.uniform(300, 700), 2)
            add(f"{m}-{day:02d}", "Pick n Pay Pretoria (Card 1234)", "Food", "Groceries", -amount)
        add(
            f"{m}-05",
            "Recurring Card Purchase: Netflix.com (Card 1234)",
            "Entertainment",
            "Digital Subscriptions",
            -99.0,
        )
        for day in (6, 20):
            add(
                f"{m}-{day:02d}",
                "Online Purchase: Uber Eats Johannesburg (Card 1234)",
                "Food",
                "Takeaways",
                -round(rng.uniform(80, 200), 2),
            )
        add(f"{m}-08", "ATM Cash Withdrawal: Absa Pretoria", "Cash", "Cash Withdrawal", -300.0)
        add(f"{m}-08", "ATM Cash Withdrawal Fee", "Fees", "Fees", -10.0, fee=True)
        for day in (12, 26):
            add(f"{m}-{day:02d}", "Card Purchase: Zandi Spaza (Card 1234)", "", "", -round(rng.uniform(30, 90), 2))
        for day in (14, 21, 28):
            add(f"{m}-{day:02d}", "SMS Notification Fee: 1 notification(s)", "Fees", "Fees", -0.35, fee=True)

    rows: list[str] = []
    bal = 1000.0
    for nr, (day, _, desc, parent, cat, amount, fee) in enumerate(sorted(entries), start=1):
        bal = round(bal + amount, 2)
        money_in = f"{amount:.2f}" if amount > 0 and not fee else ""
        money_out = f"{amount:.2f}" if amount < 0 and not fee else ""
        fee_col = f"{amount:.2f}" if fee else ""
        rows.append(
            f"{nr},{ACCOUNT},{day},{day} 10:00,{desc},X,{parent},{cat},{money_in},{money_out},{fee_col},{bal:.2f}"
        )
    return capitec_csv(rows)
