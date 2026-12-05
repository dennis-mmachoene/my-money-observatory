import pytest

from app.etl.extract.capitec_csv import CsvFormatError, extract_capitec_csv
from tests.helpers import ACCOUNT, CSV_HEADER, capitec_csv


def test_extracts_rows_and_meta():
    r = extract_capitec_csv(capitec_csv())
    assert r.meta.account_number == ACCOUNT
    assert [x.amount_cents for x in r.rows] == [100000, -20000, -1000, -35, -3999]
    assert r.rows[2].is_fee and not r.rows[1].is_fee
    assert r.rows[4].transaction_at.isoformat() == "2024-03-02T17:30:00"
    assert r.rows[4].bank_category == "Groceries"


def test_skips_no_money_rows_and_pending():
    r = extract_capitec_csv(capitec_csv())
    assert r.skipped_rows == 1
    assert any("pending" in w.lower() for w in r.warnings)
    assert all("pending" not in x.description.lower() for x in r.rows)


def test_rejects_foreign_header():
    with pytest.raises(CsvFormatError):
        extract_capitec_csv(b"Date,Amount\n2024-01-01,10\n")


def test_rejects_mixed_accounts():
    rows = [
        f"1,{ACCOUNT},2024-03-01,2024-03-01 08:00,A,A,Fees,Fees,,,-1.00,10.00",
        "2,999,2024-03-01,2024-03-01 08:00,B,B,Fees,Fees,,,-1.00,9.00",
    ]
    with pytest.raises(CsvFormatError):
        extract_capitec_csv(capitec_csv(rows))


def test_warns_at_capitec_row_cap():
    rows = [
        f"{i},{ACCOUNT},2024-03-01,2024-03-01 08:00,Fee {i},F,Fees,Fees,,,-0.01,{1000 - i / 100:.2f}"
        for i in range(1, 2001)
    ]
    r = extract_capitec_csv(capitec_csv(rows))
    assert any("export limit" in w for w in r.warnings)


def test_bad_amount_is_skipped_not_fatal():
    rows = [f"1,{ACCOUNT},2024-03-01,2024-03-01 08:00,A,A,Fees,Fees,,abc,,10.00"]
    r = extract_capitec_csv(capitec_csv(rows))
    assert r.rows == [] and r.skipped_rows == 1 and r.warnings


def test_utf8_bom_header():
    data = "﻿".encode() + CSV_HEADER.encode() + b"\n"
    assert extract_capitec_csv(data).rows == []
