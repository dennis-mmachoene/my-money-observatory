"""Loading cleaned transactions into the database, idempotently.

Guarantees:
- Importing the same file any number of times inserts each transaction once.
  The (user_id, fingerprint) unique constraint enforces this at database level.
- Overlapping statements are fine: already-known rows are counted as duplicates.
- Nothing is ever deleted because a newer statement does not contain it.
- When a richer source (CSV) sees a row first loaded from a poorer one (PDF),
  the missing detail (timestamp, original description, bank category) is filled
  in. Fields the user has edited are never touched.
- The whole import is one database transaction: it fully succeeds or leaves
  no trace except a 'failed' import record.
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.etl.transform.fingerprint import account_key
from app.etl.types import SOURCE_RICHNESS, CleanTransaction, ExtractResult, SourceType
from app.models import Account, ImportRecord, PossibleDuplicate, Transaction, TransactionSource

log = logging.getLogger(__name__)
CHUNK = 500


@dataclass
class ImportSummary:
    import_id: str
    filename: str
    source_type: str
    period_start: str | None
    period_end: str | None
    rows_extracted: int
    rows_inserted: int
    rows_duplicate: int
    rows_enriched: int
    rows_skipped: int
    rows_possible_duplicate: int
    rows_needing_review: int
    previously_imported_file: bool
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def mask_account(number: str) -> str:
    return "*" * max(len(number) - 4, 0) + number[-4:]


def _get_or_create_account(session: Session, user_id: str, meta) -> Account:  # noqa: ANN001
    key = account_key(meta.bank, meta.account_number)
    acct = session.scalar(select(Account).where(Account.user_id == user_id, Account.account_key == key))
    if acct is None:
        acct = Account(
            user_id=user_id,
            bank=meta.bank,
            account_key=key,
            account_mask=mask_account(meta.account_number),
            account_holder=meta.account_holder,
            currency=meta.currency,
        )
        session.add(acct)
        session.flush()
    elif meta.account_holder and not acct.account_holder:
        acct.account_holder = meta.account_holder
    return acct


def _existing_by_fingerprint(session: Session, user_id: str, fps: list[str]) -> dict[str, Transaction]:
    found: dict[str, Transaction] = {}
    for i in range(0, len(fps), CHUNK):
        chunk = fps[i : i + CHUNK]
        for tx in session.scalars(
            select(Transaction).where(Transaction.user_id == user_id, Transaction.fingerprint.in_(chunk))
        ):
            found[tx.fingerprint] = tx
    return found


def _enrich(existing: Transaction, new: CleanTransaction, source: SourceType) -> bool:
    """Fill gaps from a richer source. Returns True if anything changed."""
    if SOURCE_RICHNESS[source] <= SOURCE_RICHNESS[SourceType(existing.best_source)]:
        return False
    existing.description = new.description
    existing.original_description = new.original_description or existing.original_description
    existing.normalized_description = new.normalized_description
    existing.merchant = new.merchant
    existing.transaction_at = new.transaction_at or existing.transaction_at
    existing.bank_parent_category = new.bank_parent_category or existing.bank_parent_category
    existing.bank_category = new.bank_category or existing.bank_category
    existing.tx_type = new.tx_type
    existing.is_fee = new.is_fee
    if existing.category_source != "user":
        existing.is_internal_transfer = new.is_internal_transfer
        existing.category = new.category
        existing.category_source = "rule"
        existing.category_confidence = new.category_confidence
    existing.best_source = source.value
    return True


# Capitec names downloads like "account_statement_1-Nov-2026_to_7-Dec-2026.csv".
_FILE_PERIOD = re.compile(r"(\d{1,2}-[A-Za-z]{3}-\d{4})_to_(\d{1,2}-[A-Za-z]{3}-\d{4})")


def period_from_filename(filename: str, start: date | None, end: date | None) -> tuple[date | None, date | None]:
    """The statement period, widened to the dates in a Capitec file name when they fit.

    A CSV has no period of its own, so it starts at its first transaction and ends at its last. The
    file name gives the real period. It is only used when it contains every transaction (so a renamed
    file cannot shrink or move the period) and spans at most about a year.
    """
    m = _FILE_PERIOD.search(filename or "")
    if not m or start is None or end is None:
        return start, end
    try:
        named_start, named_end = (datetime.strptime(x, "%d-%b-%Y").date() for x in m.groups())
    except ValueError:
        return start, end
    if named_start <= start and named_end >= end and (named_end - named_start).days <= 400:
        return named_start, named_end
    return start, end


def load_statement(
    session: Session,
    *,
    user_id: str,
    filename: str,
    file_bytes: bytes,
    extract: ExtractResult,
    clean: list[CleanTransaction],
    warnings: list[str],
) -> ImportSummary:
    meta = extract.meta
    sha = hashlib.sha256(file_bytes).hexdigest()
    seen_before = session.scalar(
        select(ImportRecord.id).where(
            ImportRecord.user_id == user_id,
            ImportRecord.file_sha256 == sha,
            ImportRecord.status == "completed",
        )
    )
    all_warnings = list(extract.warnings) + list(warnings)
    if seen_before:
        all_warnings.insert(0, "This exact file was imported before. Nothing new will be added from it.")

    account = _get_or_create_account(session, user_id, meta)
    period_start, period_end = period_from_filename(filename, meta.period_start, meta.period_end)
    record = ImportRecord(
        user_id=user_id,
        account_id=account.id,
        filename=filename[:255],
        file_sha256=sha,
        source_type=meta.source_type.value,
        bank=meta.bank,
        period_start=period_start,
        period_end=period_end,
        rows_extracted=len(clean),
        rows_skipped=extract.skipped_rows,
    )
    session.add(record)
    session.flush()

    existing = _existing_by_fingerprint(session, user_id, [c.fingerprint for c in clean])
    inserted: list[tuple[Transaction, CleanTransaction]] = []
    seen_in_this_file: set[str] = set()
    duplicates = enriched = 0

    for c in clean:
        tx = existing.get(c.fingerprint)
        if tx is not None:
            duplicates += 1
            seen_in_this_file.add(tx.id)
            if _enrich(tx, c, meta.source_type):
                enriched += 1
            session.add(TransactionSource(transaction_id=tx.id, import_id=record.id, source_row=c.source_row))
            continue
        tx = Transaction(
            user_id=user_id,
            account_id=account.id,
            fingerprint=c.fingerprint,
            posting_date=c.posting_date,
            transaction_at=c.transaction_at,
            description=c.description[:500],
            original_description=(c.original_description or None) and c.original_description[:500],
            normalized_description=c.normalized_description[:500],
            merchant=c.merchant and c.merchant[:200],
            amount_cents=c.amount_cents,
            balance_cents=c.balance_cents,
            currency=meta.currency,
            direction=c.direction,
            is_fee=c.is_fee,
            tx_type=c.tx_type,
            bank_parent_category=c.bank_parent_category,
            bank_category=c.bank_category,
            is_internal_transfer=c.is_internal_transfer,
            category=c.category,
            category_source="rule" if c.category else None,
            category_confidence=c.category_confidence,
            needs_review=c.needs_review,
            review_reasons=c.review_reasons,
            best_source=meta.source_type.value,
            first_import_id=record.id,
        )
        session.add(tx)
        existing[c.fingerprint] = tx  # guards against an identical fingerprint later in this file
        inserted.append((tx, c))
    session.flush()
    for tx, c in inserted:
        session.add(TransactionSource(transaction_id=tx.id, import_id=record.id, source_row=c.source_row))

    possible = _flag_possible_duplicates(session, user_id, account.id, record.id, inserted, seen_in_this_file)

    record.rows_inserted = len(inserted)
    record.rows_duplicate = duplicates
    record.rows_enriched = enriched
    record.rows_possible_duplicate = possible
    record.rows_needing_review = sum(1 for _, c in inserted if c.needs_review)
    record.warnings = all_warnings
    record.status = "completed"
    record.finished_at = datetime.now(UTC)
    session.flush()

    log.info(
        "Import %s (%s): %d extracted, %d new, %d duplicate, %d enriched, %d possible duplicates",
        record.id,
        filename,
        len(clean),
        len(inserted),
        duplicates,
        enriched,
        possible,
    )
    return ImportSummary(
        import_id=record.id,
        filename=filename,
        source_type=meta.source_type.value,
        period_start=period_start.isoformat() if period_start else None,
        period_end=period_end.isoformat() if period_end else None,
        rows_extracted=len(clean),
        rows_inserted=len(inserted),
        rows_duplicate=duplicates,
        rows_enriched=enriched,
        rows_skipped=extract.skipped_rows,
        rows_possible_duplicate=possible,
        rows_needing_review=record.rows_needing_review,
        previously_imported_file=bool(seen_before),
        warnings=all_warnings,
    )


def _flag_possible_duplicates(
    session: Session,
    user_id: str,
    account_id: str,
    import_id: str,
    inserted: list[tuple[Transaction, CleanTransaction]],
    seen_in_this_file: set[str],
) -> int:
    """Flag new rows that match an older row on date and amount but not on balance.

    Only rows that this statement does NOT contain are compared, so repeated
    identical purchases inside one statement (two taxi rides at the same price)
    are not flagged.
    """
    if not inserted:
        return 0
    days = {tx.posting_date for tx, _ in inserted}
    older = session.scalars(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.account_id == account_id,
            Transaction.posting_date.in_(days),
            Transaction.first_import_id != import_id,
        )
    ).all()
    index: dict[tuple, list[Transaction]] = {}
    for o in older:
        if o.id in seen_in_this_file:
            continue
        index.setdefault((o.posting_date, o.amount_cents), []).append(o)
    count = 0
    for tx, _ in inserted:
        for match in index.get((tx.posting_date, tx.amount_cents), []):
            session.add(
                PossibleDuplicate(
                    user_id=user_id,
                    import_id=import_id,
                    transaction_id=tx.id,
                    existing_transaction_id=match.id,
                    reason=(
                        "Same date and amount as a transaction from an earlier statement, "
                        "but a different running balance."
                    ),
                )
            )
            tx.needs_review = True
            tx.review_reasons = [*tx.review_reasons, "Possible duplicate of an earlier transaction."]
            count += 1
            break
    return count


def record_failed_import(
    session: Session, *, user_id: str, filename: str, file_bytes: bytes, source_type: str, error: str
) -> str:
    rec = ImportRecord(
        user_id=user_id,
        filename=filename[:255],
        file_sha256=hashlib.sha256(file_bytes).hexdigest(),
        source_type=source_type,
        bank="unknown",
        status="failed",
        error=error[:2000],
        finished_at=datetime.now(UTC),
    )
    session.add(rec)
    session.flush()
    return rec.id


__all__ = ["ImportSummary", "IntegrityError", "load_statement", "record_failed_import"]
