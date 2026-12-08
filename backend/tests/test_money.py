import pytest

from app.etl.money import MoneyParseError, format_rands, to_cents


@pytest.mark.parametrize(
    "text,cents",
    [
        ("1 240.00", 124000),
        ("-1 240.00", -124000),
        ("-R1 240.00", -124000),
        ("R4 321.09", 432109),
        ("-0.35", -35),
        ("30", 3000),
        ("1 000.50", 100050),
        ("(12.00)", -1200),
        ("1,234.56", 123456),
    ],
)
def test_to_cents(text, cents):
    assert to_cents(text) == cents


@pytest.mark.parametrize("empty", [None, "", "   ", float("nan")])
def test_empty_is_none(empty):
    assert to_cents(empty) is None


def test_garbage_raises():
    with pytest.raises(MoneyParseError):
        to_cents("abc")


def test_no_float_drift():
    assert to_cents("0.10") + to_cents("0.20") == 30


def test_format_rands():
    assert format_rands(-123456) == "-R1 234.56"
    assert format_rands(5) == "R0.05"


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-inf", "1e5", "1E-3", "12.3.4", float("inf")])
def test_odd_number_forms_are_refused(value):
    """Audit F15: these must be a clear parse error, not a crash or a huge amount."""
    with pytest.raises(MoneyParseError):
        to_cents(value)
