import pytest

from app.analytics.categories import CATEGORIES, categorise


def cat(desc, amount=-10000, tx_type="card_purchase", bank=None, merchant=None, internal=False, fee=False):
    return categorise(
        description=desc,
        merchant=merchant,
        amount_cents=amount,
        tx_type=tx_type,
        bank_category=bank,
        is_internal_transfer=internal,
        is_fee=fee,
    )


@pytest.mark.parametrize(
    "desc,amount,tx_type,bank,expected",
    [
        ("Payment Received: Acme Payroll Transfer 1234567890", 2500000, "incoming_payment", "Wage", "salary"),
        (
            "Payment Received: October Stipend Payment 1111111111",
            380000,
            "incoming_payment",
            "Other Income",
            "bursary_stipend",
        ),
        ("Payment Received: Nrmlsassa Lp 100000000 Pension", 35000, "incoming_payment", "Pension", "government_grant"),
        ("Payment Received: K Sample", 50000, "incoming_payment", "Other Income", "money_from_people"),
        ("Online Purchase: Uber Eats Johannesburg (Card 1234)", -3570, "online_card", "Takeaways", "takeaways"),
        (
            "Recurring Card Purchase: Dl Bolt Maitland (Card 1234)",
            -3700,
            "recurring_card",
            "Public Transport",
            "ride_hailing",
        ),
        ("Banking App Voucher Purchase: OTT (GBDKJCPVPID2)", -10000, "voucher", "Betting/Lottery", "betting"),
        (
            "Payment Received: Rtc 1617e25689 Betway78645095",
            5000,
            "incoming_payment",
            "Betting/Lottery",
            "betting_winnings",
        ),
        ("Staff Canteen Pretoria (Card 1234)", -8800, "card_purchase", "Doctors & Therapists", "takeaways"),
        ("Banking App Immediate Payment: Mama", -100000, "instant_payment", "Children & Dependants", "family_support"),
        ("Eft Debit Order (1234567890): Bonitas (ABC 0001)", -99500, "debit_order", "Medical Aid", "medical_aid"),
        (
            "Online Purchase: PayJustNow Claremont (Card 1234)",
            -54800,
            "online_card",
            "Store Account Payments",
            "debt_repayment",
        ),
        (
            "Immediate Capitec Pay Payment: RCG Markets (1234567890 12345)",
            -5000,
            "capitec_pay",
            "Digital Payments",
            "investing",
        ),
        ("Pick n Pay Pretoria (Card 1234)", -36523, "card_purchase", "Groceries", "groceries"),
        ("ATM Cash Withdrawal: Absa Sandton City", -20000, "atm_withdrawal", "Cash Withdrawal", "cash"),
        (
            "Banking App Immediate Payment: Mrs A Example",
            -267000,
            "instant_payment",
            "Digital Payments",
            "payments_to_people",
        ),
    ],
)
def test_rules(desc, amount, tx_type, bank, expected):
    from app.etl.transform.normalize import extract_merchant
    from app.etl.types import RawTransaction

    raw = RawTransaction(source_row=1, posting_date=None, description=desc, amount_cents=amount, balance_cents=0)
    assert cat(desc, amount, tx_type, bank, merchant=extract_merchant(raw, tx_type)).category == expected


def test_internal_and_fee_first():
    assert cat("Live Better Round-up Transfer", internal=True).category == "internal_transfer"
    assert cat("SMS Notification Fee", fee=True, tx_type="fee").category == "bank_fees"


def test_refund_of_online_purchase():
    assert cat("Purchase Refund: Shein Singapore (Card 1234)", 138400, "refund", "Refunds").category == "refund"


def test_unknown_is_low_confidence():
    r = cat("Something Strange", tx_type="other_out")
    assert r.category == "uncategorised" and r.confidence < 0.5


def test_every_category_has_known_group():
    from app.analytics.categories import GROUPS

    assert all(c.group in GROUPS for c in CATEGORIES.values())


def test_local_rules_file(tmp_path, monkeypatch):
    from app.analytics import categories

    f = tmp_path / "rules.json"
    f.write_text(
        '[{"pattern": "acme canteen", "category": "takeaways"}, {"pattern": "x", "category": "yachts"},'
        ' {"pattern": "(", "category": "groceries"}, {"nope": 1}]'
    )
    rules = categories.load_local_rules(f)
    assert [c for _, c in rules] == ["takeaways"]  # bad entries skipped, never crash
    monkeypatch.setattr(categories, "LOCAL_RULES", rules)
    assert cat("Acme Canteen Pretoria (Card 1234)", bank="Doctors & Therapists").category == "takeaways"


def test_missing_or_broken_local_rules_file(tmp_path):
    from app.analytics.categories import load_local_rules

    assert load_local_rules(tmp_path / "absent.json") == []
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert load_local_rules(bad) == []
