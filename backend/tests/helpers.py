"""Synthetic Capitec-style statements for tests.

Real statements are private and are never committed. These builders produce
files with the same structure (and, for the PDF, the same column positions)
so the extractors are exercised end to end.
"""

from __future__ import annotations

import io

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

CSV_HEADER = (
    "Nr,Account,Posting Date,Transaction Date,Description,Original Description,"
    "Parent Category,Category,Money In,Money Out,Fee,Balance"
)
ACCOUNT = "1234567890"


def capitec_csv(rows: list[str] | None = None) -> bytes:
    """Default rows describe the same money movements as capitec_pdf()."""
    rows = (
        rows
        if rows is not None
        else [
            f"1,{ACCOUNT},2024-03-01,2024-03-01 08:00,Payment Received: Test Employer,TEST EMPLOYER,Other Income,Other Income,1000.00,,,1100.00",
            f"2,{ACCOUNT},2024-03-02,2024-03-02 09:00,ATM Cash Withdrawal: Some Atm Pretoria Lpza,ATM PRETORIA,Cash,Cash Withdrawal,,-200.00,,900.00",
            f"3,{ACCOUNT},2024-03-02,2024-03-02 09:00,ATM Cash Withdrawal Fee,ATM FEE,Fees,Fees,,,-10.00,890.00",
            f"4,{ACCOUNT},2024-03-02,2024-03-02 23:00,SMS Notification Fee: 1 notification(s),SMS,Fees,Fees,,,-0.35,889.65",
            f"5,{ACCOUNT},2024-03-03,2024-03-02 17:30,Card Purchase: Shop (Card 1234),SHOP PRETORIA ZA,Food,Groceries,,-39.99,,849.66",
            f"6,{ACCOUNT},2024-03-03,2024-03-03 10:00,Acc Status Enq Google,ACC STATUS,,,,,,",
            f"7,{ACCOUNT},2024-03-04,2024-03-04 10:00,(Pending) Shop (Card 1234),SHOP,Food,Groceries,,-10.00,,",
        ]
    )
    return ("\n".join([CSV_HEADER, *rows]) + "\n").encode()


# Column positions measured from a real Capitec statement (points).
X_DATE, X_DESC, X_CAT = 35.0, 84.6, 300.0
X_IN_HDR, X_OUT_HDR, X_FEE_HDR, X_BAL_HDR = 376.6, 428.7, 496.2, 529.5
R_IN, R_OUT, R_FEE, R_BAL = 411.2, 469.9, 513.1, 560.2


def capitec_pdf(include_pending: bool = True) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    height = A4[1]
    c.setFont("Helvetica", 8)

    def at(x: float, top: float, text: str) -> None:
        c.drawString(x, height - top, text)

    def right(x: float, top: float, text: str) -> None:
        c.drawRightString(x, height - top, text)

    at(35, 20, "24hr Client Care Centre capitecbank.co.za")
    at(35, 40, "Main Account Statement")
    at(35, 52, "MR TEST PERSON SAMPLE Capitec Bank Limited")
    at(35, 64, f"Account {ACCOUNT} VAT Registration Number 4680173723")
    at(35, 76, "From Date: 01/03/2024 Opening Balance: R100.00")
    at(35, 88, "To Date: 03/03/2024 Closing Balance: R849.66")

    top = 130
    for x, word in [
        (X_DATE, "Date"),
        (X_DESC, "Description"),
        (X_CAT, "Category"),
        (X_IN_HDR, "Money"),
        (X_IN_HDR + 27.5, "In"),
        (X_OUT_HDR, "Money"),
        (X_OUT_HDR + 27.5, "Out"),
        (X_FEE_HDR, "Fee*"),
        (X_BAL_HDR, "Balance"),
    ]:
        at(x, top, word)

    def row(t: float, date: str, desc: str, cat: str, mi: str = "", mo: str = "", fee: str = "", bal: str = "") -> None:
        at(X_DATE, t, date)
        at(X_DESC, t, desc)
        at(X_CAT, t, cat)
        if mi:
            right(R_IN, t, mi)
        if mo:
            right(R_OUT, t, mo)
        if fee:
            right(R_FEE, t, fee)
        if bal:
            right(R_BAL, t, bal)

    row(145, "01/03/2024", "Payment Received: Test Employer", "Other Income", mi="1 000.00", bal="1 100.00")
    row(157, "02/03/2024", "ATM Cash Withdrawal: Some Atm Pretoria", "Cash", mo="-200.00", fee="-10.00", bal="890.00")
    at(X_DESC, 169, "Lpza")
    at(X_CAT, 169, "Withdrawal")
    row(181, "02/03/2024", "SMS Notification Fee: 1 notification(s)", "Fees", fee="-0.35", bal="889.65")
    row(193, "03/03/2024", "Card Purchase: Shop (Card 1234)", "Groceries", mo="-39.99*", bal="849.66")
    row(205, "03/03/2024", "Acc Status Enq Google", "")
    at(35, 225, "* Includes VAT at 15%")
    if include_pending:
        c.showPage()
        c.setFont("Helvetica", 8)
        for x, word in [
            (X_DATE, "Date"),
            (X_DESC, "Description"),
            (X_CAT, "Category"),
            (X_IN_HDR, "Money"),
            (X_IN_HDR + 27.5, "In"),
            (X_OUT_HDR, "Money"),
            (X_OUT_HDR + 27.5, "Out"),
            (X_FEE_HDR, "Fee*"),
            (X_BAL_HDR, "Balance"),
        ]:
            at(x, 40, word)
        at(35, 60, "Pending Card Transactions")
        at(35, 72, "04/03/2024 Shop (Card 1234) -R10.00")
    c.save()
    return buf.getvalue()
