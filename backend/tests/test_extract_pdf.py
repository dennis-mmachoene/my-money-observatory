import pytest

from app.etl.extract.capitec_pdf import PdfFormatError, extract_capitec_pdf
from tests.helpers import ACCOUNT, capitec_pdf


def test_meta_from_first_page():
    r = extract_capitec_pdf(capitec_pdf())
    m = r.meta
    assert m.account_number == ACCOUNT
    assert m.account_holder == "Mr Test Person Sample"
    assert (m.period_start.isoformat(), m.period_end.isoformat()) == ("2024-03-01", "2024-03-03")
    assert (m.opening_balance_cents, m.closing_balance_cents) == (10000, 84966)


def test_inline_fee_is_split_with_csv_balances():
    rows = extract_capitec_pdf(capitec_pdf()).rows
    assert [(x.amount_cents, x.balance_cents, x.is_fee) for x in rows] == [
        (100000, 110000, False),
        (-20000, 90000, False),  # principal: balance before the fee came off
        (-1000, 89000, True),  # fee: printed balance
        (-35, 88965, True),
        (-3999, 84966, False),  # trailing '*' VAT marker stripped
    ]


def test_wrapped_text_is_joined():
    rows = extract_capitec_pdf(capitec_pdf()).rows
    assert rows[1].description == "ATM Cash Withdrawal: Some Atm Pretoria Lpza"
    assert rows[1].bank_category == "Cash Withdrawal"


def test_no_money_rows_skipped_and_pending_ignored():
    r = extract_capitec_pdf(capitec_pdf())
    assert r.skipped_rows == 1
    assert len(r.rows) == 5


def test_not_a_pdf():
    with pytest.raises(PdfFormatError):
        extract_capitec_pdf(b"hello")


def test_glued_word_is_split_at_category_column():
    from app.etl.extract.capitec_pdf import _split_at

    chars = [
        {"text": t, "x0": x, "x1": x + 4}
        for t, x in zip("45Salary", [284, 288, 299, 304, 308, 311, 315, 318], strict=True)
    ]
    word = {"text": "45Salary", "x0": 284, "x1": 322, "top": 10, "bottom": 18, "chars": chars}
    parts = _split_at([word], 296)
    assert [p["text"] for p in parts] == ["45", "Salary"]


def test_a_pdf_that_is_not_a_capitec_statement_is_refused_after_page_one():
    """Audit F3: a long unrelated PDF must be turned away before every page is parsed."""
    import io

    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for page in range(40):
        c.drawString(72, 760, f"Quarterly newsletter, page {page + 1}")
        c.showPage()
    c.save()
    with pytest.raises(PdfFormatError, match="Capitec"):
        extract_capitec_pdf(buf.getvalue())
