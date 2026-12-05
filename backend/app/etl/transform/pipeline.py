"""Turns an ExtractResult into validated CleanTransactions."""

from __future__ import annotations

from app.analytics.categories import categorise
from app.etl.transform.fingerprint import FingerprintFactory, account_key, base_key
from app.etl.transform.normalize import (
    assess_transfer,
    detect_tx_type,
    extract_merchant,
    normalize_description,
    owner_tokens,
)
from app.etl.types import CleanTransaction, ExtractResult


class TransformError(ValueError):
    pass


def transform(result: ExtractResult, account_holder: str | None = None) -> list[CleanTransaction]:
    meta = result.meta
    if not meta.account_number:
        raise TransformError("Could not find the account number in this statement.")
    acct = account_key(meta.bank, meta.account_number)
    owner = owner_tokens(account_holder or meta.account_holder)
    factory = FingerprintFactory()
    out: list[CleanTransaction] = []

    for raw in result.rows:
        if raw.amount_cents == 0:
            continue
        norm = normalize_description(raw.description)
        tx_type = detect_tx_type(raw)
        merchant = extract_merchant(raw, tx_type)
        internal, reasons = assess_transfer(raw, tx_type, merchant, owner)
        if tx_type in {"other_in", "other_out"}:
            reasons.append("Transaction type could not be recognised.")
        cat = categorise(
            description=raw.description,
            merchant=merchant,
            amount_cents=raw.amount_cents,
            tx_type=tx_type,
            bank_category=raw.bank_category,
            is_internal_transfer=internal,
            is_fee=raw.is_fee or tx_type == "fee",
        )
        if cat.confidence < 0.5:
            reasons.append("Category could not be worked out with confidence.")
        fp = factory.make(base_key(acct, raw.posting_date, raw.amount_cents, raw.balance_cents, norm))
        out.append(
            CleanTransaction(
                fingerprint=fp,
                source_row=raw.source_row,
                posting_date=raw.posting_date,
                transaction_at=raw.transaction_at,
                description=raw.description,
                original_description=raw.original_description,
                normalized_description=norm,
                merchant=merchant,
                amount_cents=raw.amount_cents,
                balance_cents=raw.balance_cents,
                direction="in" if raw.amount_cents > 0 else "out",
                is_fee=raw.is_fee or tx_type == "fee",
                tx_type=tx_type,
                bank_parent_category=raw.bank_parent_category,
                bank_category=raw.bank_category,
                is_internal_transfer=internal,
                needs_review=bool(reasons),
                review_reasons=reasons,
                category=cat.category,
                category_confidence=cat.confidence,
            )
        )
    return out
