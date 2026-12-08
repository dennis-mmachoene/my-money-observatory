import pytest
from sqlalchemy import func, select

from app.db import session_scope
from app.etl.service import StatementImportError, import_statement
from app.models import ImportRecord, PossibleDuplicate, Transaction, TransactionSource
from tests.helpers import ACCOUNT, capitec_csv, capitec_pdf

pytestmark = pytest.mark.usefixtures("db")

USER = "user-a"


def count(model, **where):
    with session_scope() as s:
        stmt = select(func.count()).select_from(model)
        for k, v in where.items():
            stmt = stmt.where(getattr(model, k) == v)
        return s.scalar(stmt)


def test_same_file_five_times_is_idempotent():
    data = capitec_csv()
    first = import_statement(USER, "a.csv", data)
    assert first.rows_inserted == 5
    for _ in range(4):
        again = import_statement(USER, "a.csv", data)
        assert again.rows_inserted == 0 and again.rows_duplicate == 5
        assert again.previously_imported_file
    assert count(Transaction) == 5
    assert count(ImportRecord, status="completed") == 5


def test_pdf_then_csv_merges_and_enriches():
    pdf = import_statement(USER, "s.pdf", capitec_pdf())
    assert pdf.rows_inserted == 5
    csv = import_statement(USER, "s.csv", capitec_csv())
    assert csv.rows_inserted == 0 and csv.rows_duplicate == 5 and csv.rows_enriched == 5
    with session_scope() as s:
        fee = s.scalar(select(Transaction).where(Transaction.amount_cents == -1000))
        assert fee.description == "ATM Cash Withdrawal Fee"  # CSV wording replaced "Fee: ..."
        assert fee.transaction_at is not None and fee.best_source == "csv"
        assert s.scalar(select(func.count()).select_from(TransactionSource)) == 10  # lineage for both files


def test_csv_then_pdf_keeps_csv_detail():
    import_statement(USER, "s.csv", capitec_csv())
    pdf = import_statement(USER, "s.pdf", capitec_pdf())
    assert pdf.rows_inserted == 0 and pdf.rows_enriched == 0
    with session_scope() as s:
        assert s.scalar(select(func.count()).where(Transaction.best_source == "csv")) == 5


def test_overlap_adds_only_new_rows_and_never_deletes():
    import_statement(USER, "full.csv", capitec_csv())
    later = capitec_csv(
        [
            f"1,{ACCOUNT},2024-03-03,2024-03-02 17:30,Card Purchase: Shop (Card 1234),SHOP,Food,Groceries,,-39.99,,849.66",
            f"2,{ACCOUNT},2024-03-05,2024-03-05 10:00,Card Purchase: Cafe (Card 1234),CAFE,Food,Takeaways,,-20.00,,829.66",
        ]
    )
    s = import_statement(USER, "later.csv", later)
    assert (s.rows_inserted, s.rows_duplicate) == (1, 1)
    assert count(Transaction) == 6  # rows absent from the later file are kept


def test_identical_rows_in_one_file_both_kept():
    rows = [
        f"1,{ACCOUNT},2024-03-01,2024-03-01 08:00,Banking App Prepaid Purchase: MTN,MTN,Communication,Cellphone,,-5.00,,95.00",
        f"2,{ACCOUNT},2024-03-01,2024-03-01 08:01,Banking App Correction: Prepaid Purchase,MTN,Communication,Cellphone,5.00,,,100.00",
        f"3,{ACCOUNT},2024-03-01,2024-03-01 08:02,Banking App Prepaid Purchase: MTN,MTN,Communication,Cellphone,,-5.00,,95.00",
    ]
    assert import_statement(USER, "x.csv", capitec_csv(rows)).rows_inserted == 3
    assert import_statement(USER, "x.csv", capitec_csv(rows)).rows_inserted == 0


def test_users_are_isolated():
    import_statement("user-a", "a.csv", capitec_csv())
    b = import_statement("user-b", "a.csv", capitec_csv())
    assert b.rows_inserted == 5 and not b.previously_imported_file
    assert count(Transaction, user_id="user-a") == 5
    assert count(Transaction, user_id="user-b") == 5


def test_possible_duplicate_is_flagged_not_dropped():
    import_statement(
        USER,
        "a.csv",
        capitec_csv(
            [
                f"1,{ACCOUNT},2024-03-01,2024-03-01 08:00,Card Purchase: Shop (Card 1234),S,Food,Groceries,,-50.00,,950.00",
            ]
        ),
    )
    # Same day and amount, different balance, from a different statement.
    s = import_statement(
        USER,
        "b.csv",
        capitec_csv(
            [
                f"1,{ACCOUNT},2024-03-01,2024-03-01 08:00,Card Purchase: Shop (Card 1234),S,Food,Groceries,,-50.00,,940.00",
            ]
        ),
    )
    assert s.rows_inserted == 1 and s.rows_possible_duplicate == 1
    assert count(PossibleDuplicate) == 1


def test_bad_file_records_failed_import():
    with pytest.raises(StatementImportError):
        import_statement(USER, "x.csv", b"not,a,statement\n")
    assert count(ImportRecord, status="failed") == 1
    assert count(Transaction) == 0


def test_unsupported_extension():
    with pytest.raises(StatementImportError):
        import_statement(USER, "x.xlsx", b"PK")


def test_raw_account_number_not_stored():
    import_statement(USER, "a.csv", capitec_csv())
    from app.models import Account

    with session_scope() as s:
        acct = s.scalar(select(Account))
        assert acct.account_mask == "******7890"
        assert ACCOUNT not in acct.account_key


def test_statement_period_comes_from_a_capitec_file_name_when_it_fits():
    from datetime import date

    from app.etl.load import period_from_filename

    name = "account_statement_1-Nov-2026_to_7-Dec-2026.csv"
    assert period_from_filename(name, date(2026, 11, 2), date(2026, 12, 6)) == (date(2026, 11, 1), date(2026, 12, 7))
    # A renamed file whose dates do not contain the transactions is ignored.
    assert period_from_filename(name, date(2026, 10, 20), date(2026, 12, 6)) == (date(2026, 10, 20), date(2026, 12, 6))
    assert period_from_filename("statement.csv", date(2026, 11, 2), date(2026, 12, 6)) == (
        date(2026, 11, 2),
        date(2026, 12, 6),
    )
