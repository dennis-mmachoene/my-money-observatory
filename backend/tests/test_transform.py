from datetime import date

from app.etl.extract.capitec_csv import extract_capitec_csv
from app.etl.extract.capitec_pdf import extract_capitec_pdf
from app.etl.transform.fingerprint import FingerprintFactory
from app.etl.transform.normalize import (
    detect_tx_type,
    extract_merchant,
    normalize_description,
    owner_tokens,
)
from app.etl.transform.pipeline import transform
from app.etl.transform.validate import daily_balance_breaks, validate_extract
from app.etl.types import RawTransaction
from tests.helpers import capitec_csv, capitec_pdf


def raw(desc, amount=-100, fee=False, cat=None, parent=None, bal=1000, day=1):
    return RawTransaction(
        source_row=1,
        posting_date=date(2024, 3, day),
        description=desc,
        amount_cents=amount,
        balance_cents=bal,
        is_fee=fee,
        bank_category=cat,
        bank_parent_category=parent,
    )


def test_csv_and_pdf_give_identical_fingerprints():
    a = [t.fingerprint for t in transform(extract_capitec_csv(capitec_csv()))]
    b = [t.fingerprint for t in transform(extract_capitec_pdf(capitec_pdf()))]
    assert a == b


def test_occurrence_keeps_identical_keys_apart():
    f = FingerprintFactory()
    assert f.make("k") != f.make("k")


def test_tx_types():
    cases = {
        "Card Purchase: MTN Rosebank (Card 1234)": "card_purchase",
        "Recurring Card Purchase: Netflix Los Gatos (Card 1234)": "recurring_card",
        "Online Purchase: Takealot Cape Town (Card 1234)": "online_card",
        "ATM Cash Withdrawal: Absa Sandton City": "atm_withdrawal",
        "Banking App Cash Sent: C*******234": "cash_send",
        "Eft Debit Order (1234567890): Bonitas (ABC 0001)": "debit_order",
        "Banking App Immediate Payment: Mama": "instant_payment",
        "Banking App External PayShap Payment: Bless": "payshap_out",
        "Banking App Prepaid Purchase: Vodacom": "prepaid",
        "Live Better Round-up Transfer": "savings_transfer",
        "Banking App Transfer to Thabo: Transfer": "own_account_transfer",
        "Interest Received": "interest",
        "Card Purchase & Cashback (R500.00): Pick n Pay Pretoria (Card 1234)": "card_purchase",
        "Purchase Refund: Shein Singapore (Card 1234)": "refund",
    }
    for desc, expected in cases.items():
        assert detect_tx_type(raw(desc)) == expected, desc
    assert detect_tx_type(raw("Payment Received: K Sample", amount=50000)) == "incoming_payment"
    assert detect_tx_type(raw("Monthly Account Admin Fee", fee=True)) == "fee"


def test_merchant_and_normalized_description():
    r = raw("Card Purchase: Pick n Pay Pretoria (Card 1234)")
    assert extract_merchant(r, "card_purchase") == "Pick n Pay Pretoria"
    assert extract_merchant(raw("Banking App Immediate Payment: Mama"), "instant_payment") == "Mama"
    assert normalize_description("Eft Debit Order (1234567890): Bonitas (ABC 0001)") == "eft debit order bonitas"


def test_owner_tokens_exclude_surname():
    assert owner_tokens("Mr Thabo Sipho Example") == {"thabo", "sipho"}


def test_own_transfer_flags_need_review_but_family_does_not():
    ex = extract_capitec_csv(
        capitec_csv(
            [
                "1,1234567890,2024-03-01,2024-03-01 08:00,Payment Received: K Sample,X,Other Income,Other Income,500.00,,,600.00",
                "2,1234567890,2024-03-01,2024-03-01 09:00,Banking App External Payment: Test Person,X,Uncategorised,Uncategorised,,-100.00,,500.00",
            ]
        )
    )
    ex.meta.account_holder = "Mr Test Person Sample"
    family, own = transform(ex)
    assert not family.needs_review
    assert own.needs_review and not own.is_internal_transfer


def test_bank_transfer_category_is_internal():
    ex = extract_capitec_csv(
        capitec_csv(
            [
                "1,1234567890,2024-03-01,2024-03-01 08:00,Live Better Round-up Transfer,LB,Transfer,Transfer,,-5.00,,95.00",
            ]
        )
    )
    (t,) = transform(ex)
    assert t.is_internal_transfer and t.tx_type == "savings_transfer"


def test_daily_balance_breaks():
    good = [raw("a", -100, bal=900, day=1), raw("b", -100, bal=800, day=2)]
    bad = [raw("a", -100, bal=900, day=1), raw("b", -100, bal=790, day=2)]
    assert daily_balance_breaks(good) == []
    assert daily_balance_breaks(bad) == [date(2024, 3, 2)]


def test_daily_check_tolerates_order_within_day():
    rows = [raw("a", -100, bal=900, day=1), raw("c", 50, bal=850, day=2), raw("b", -100, bal=800, day=2)]
    assert daily_balance_breaks(rows) == []  # printed order differs from posting order


def test_pdf_opening_closing_match():
    assert validate_extract(extract_capitec_pdf(capitec_pdf())) == []
