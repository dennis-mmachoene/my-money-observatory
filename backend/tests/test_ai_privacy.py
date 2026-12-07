"""People's names never reach the language model."""

from app.ai.privacy import Aliases
from tests.analytics_helpers import frame


def _data():
    rows = []
    for m in ("2026-01", "2026-02", "2026-03"):
        rows += [
            (f"{m}-25", "Payment Received: Acme Payroll", 20000, "salary", "incoming_payment", "Acme Payroll"),
            (f"{m}-02", "Pick n Pay", -900, "groceries", "card_purchase", "Pick n Pay"),
            (
                f"{m}-05",
                "Immediate Payment: Zandi Mokoena",
                -1500,
                "family_support",
                "instant_payment",
                "Zandi Mokoena",
            ),
            (f"{m}-06", "Immediate Payment: Thabo", -200, "payments_to_people", "instant_payment", "Thabo"),
            (f"{m}-07", "Payment Received: Lerato K", 300, "money_from_people", "incoming_payment", "Lerato K"),
            (f"{m}-08", "External Payment: Vodacom", -399, "internet_phone", "eft_out", "Vodacom"),
            (f"{m}-20", "Banking App Transfer to Sipho", -1000, "internal_transfer", "own_account_transfer", "Sipho"),
        ]
    return frame(rows)


def test_people_get_aliases_numbered_by_money_moved():
    a = Aliases(_data())
    assert a.payee("Zandi Mokoena") == "Person 1"  # most money moved
    assert a.payee("Lerato K") == "Person 2"
    assert a.payee("Thabo") == "Person 3"
    assert a.restore("Person 1 and Person 3") == "Zandi Mokoena and Thabo"


def test_employer_own_account_and_businesses():
    a = Aliases(_data())
    assert a.payee("Acme Payroll") == "Your employer"
    assert a.payee("Sipho") == "Your own account"
    assert a.payee("Pick n Pay") == "Pick n Pay"
    assert a.payee("Vodacom") == "Vodacom"  # a rule recognised a business, so it keeps its name


def test_hide_replaces_names_anywhere_and_keeps_amounts():
    a = Aliases(_data())
    text = "ZANDI  mokoena: paid monthly, usually R1 500.00. Ref 12345678901. Lerato K sent R300."
    out = a.hide({"items": [text]})["items"][0]
    assert "zandi" not in out.lower() and "lerato" not in out.lower()
    assert "Person 1" in out and "Person 2" in out
    assert "R1 500.00" in out and "R300" in out  # money is kept
    assert "12345678901" not in out  # long reference numbers are masked


def test_first_names_alone_are_hidden_too():
    a = Aliases(_data())
    assert a.hide("How much did I send zandi last month?") == "How much did I send Person 1 last month?"
    assert a.hide("Mokoena") == "Person 1"
    assert a.hide("Lerato") == "Person 2"


def test_names_inside_other_words_are_left_alone():
    a = Aliases(_data())
    assert a.hide("Thabong is a place") == "Thabong is a place"


def test_unknown_alias_is_left_as_is():
    assert Aliases(_data()).restore("Person 99") == "Person 99"


def test_empty_data():
    a = Aliases(frame([]))
    assert a.payee("Anyone") == "Anyone" and a.hide("text") == "text"
