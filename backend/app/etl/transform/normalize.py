"""Cleaning and standardisation of raw transactions.

Rules here are deterministic and explainable. They do NOT decide spending
categories (that is the classifier's job in Phase 3). They decide:
- the transaction type (card purchase, debit order, ATM, PayShap, ...)
- a cleaned merchant / counterparty name
- whether a row is likely a transfer between the user's own accounts
- whether a row should be reviewed by the user
"""

from __future__ import annotations

import re

from app.etl.types import RawTransaction

# Order matters: first match wins.
TX_TYPE_RULES: list[tuple[str, re.Pattern]] = [
    ("fee", re.compile(r"\bfee\b|^fee:", re.I)),
    ("interest", re.compile(r"^interest received", re.I)),
    ("savings_transfer", re.compile(r"live better|transfer (from|to) live better", re.I)),
    ("set_off", re.compile(r"^set-off applied", re.I)),
    (
        "own_account_transfer",
        re.compile(r"banking app transfer (to|received from)|^ussd transfer|^transfer from", re.I),
    ),
    (
        "refund",
        re.compile(
            r"purchase refund|chargeback|client care adjustment|^correction|atm correction|app correction", re.I
        ),
    ),
    ("debit_order", re.compile(r"debit order|debicheck", re.I)),
    ("atm_withdrawal", re.compile(r"(atm )?cash withdrawal", re.I)),
    ("cash_send", re.compile(r"cash sent", re.I)),
    ("cash_deposit", re.compile(r"cash deposit", re.I)),
    ("payshap_out", re.compile(r"payshap payment(?! received)", re.I)),
    ("payshap_in", re.compile(r"payshap .*payment received", re.I)),
    ("instant_payment", re.compile(r"immediate payment", re.I)),
    ("eft_out", re.compile(r"external payment|ussd payment|swift payment(?! received)", re.I)),
    ("incoming_payment", re.compile(r"payment received", re.I)),
    ("prepaid", re.compile(r"prepaid purchase|capitec connect", re.I)),
    ("voucher", re.compile(r"voucher purchase|lotto payment", re.I)),
    ("capitec_pay", re.compile(r"capitec pay", re.I)),
    ("recurring_card", re.compile(r"^recurring card purchase", re.I)),
    ("online_card", re.compile(r"^online purchase|^international online", re.I)),
    ("card_purchase", re.compile(r"\(card \d{4}\)|^card purchase", re.I)),
]

PREFIX_RE = re.compile(
    r"^(eft debit order \([\d ]+\)|debicheck debit order \([\d ]+\)|registered debit order|"
    r"recurring card purchase|card purchase|online purchase|banking app immediate payment|"
    r"banking app external payshap payment|banking app external immediate payment|"
    r"banking app external payment|banking app payshap payment|immediate capitec pay payment|"
    r"capitec pay payment|payment received|payshap (account |cellphone )?payment received|"
    r"internet banking external payment|swift payment received|atm cash withdrawal|cash withdrawal|"
    r"banking app prepaid purchase|purchase refund|card purchase & cashback \(r[\d.]+\)|"
    r"purchase & cash \(r[\d.]+\))\s*:\s*",
    re.I,
)
CARD_RE = re.compile(r"\s*\(card [\d*]+\)\s*", re.I)
LONG_NUMBER_RE = re.compile(r"\b[\w*]*\d{5,}[\w*]*\b")
REF_IN_BRACKETS_RE = re.compile(r"\((?:[^)]*\d{3,}[^)]*)\)")
SPACES_RE = re.compile(r"\s+")

# Categories Capitec uses for transfers between the client's own pockets/accounts.
BANK_TRANSFER_CATEGORIES = {"transfer"}


def normalize_description(text: str) -> str:
    """Lower-case, strip card numbers, long references and punctuation noise.

    Used for matching and for the ML classifier, not for display.
    """
    t = CARD_RE.sub(" ", text)
    t = REF_IN_BRACKETS_RE.sub(" ", t)
    t = LONG_NUMBER_RE.sub(" ", t)
    t = re.sub(r"[^a-zA-Z0-9&' ]", " ", t)
    return SPACES_RE.sub(" ", t).strip().lower()


def detect_tx_type(raw: RawTransaction) -> str:
    if raw.is_fee:
        return "fee"
    for name, pattern in TX_TYPE_RULES:
        if pattern.search(raw.description):
            return name
    return "other_in" if raw.amount_cents > 0 else "other_out"


def extract_merchant(raw: RawTransaction, tx_type: str) -> str | None:
    """A readable counterparty name, e.g. 'Pick n Pay Pretoria' or 'Mama'."""
    if tx_type in {"fee", "interest", "savings_transfer", "set_off"}:
        return None
    name = PREFIX_RE.sub("", raw.description)
    name = CARD_RE.sub(" ", name)
    name = REF_IN_BRACKETS_RE.sub(" ", name)
    name = re.sub(r"\bc\*{3,}\d+\b", " ", name, flags=re.I)  # masked cash-send refs
    name = SPACES_RE.sub(" ", name).strip(" :-")
    return name or None


TITLES = {"mr", "mrs", "ms", "miss", "dr", "prof"}


def owner_tokens(account_holder: str | None) -> set[str]:
    """Given names of the account holder, used to spot own-account transfers.

    The surname is left out on purpose: family members share it, and a payment
    from a parent is income, not a transfer between your own accounts.
    """
    if not account_holder:
        return set()
    parts = [p.lower() for p in re.split(r"\s+", account_holder.strip()) if p]
    parts = [p for p in parts if p not in TITLES]
    given = parts[:-1] if len(parts) > 1 else parts
    return {p for p in given if len(p) > 2}


def assess_transfer(raw: RawTransaction, tx_type: str, merchant: str | None, owner: set[str]) -> tuple[bool, list[str]]:
    """Return (is_internal_transfer, review_reasons).

    We only mark a transfer as internal when the evidence is strong (bank's own
    transfer category or savings pocket movements). Payments that merely
    mention the owner's name are flagged for review instead of assumed.
    """
    reasons: list[str] = []
    bank_cat = (raw.bank_parent_category or raw.bank_category or "").strip().lower()
    if tx_type in {"savings_transfer", "own_account_transfer"}:
        return True, reasons
    if bank_cat in BANK_TRANSFER_CATEGORIES and tx_type != "set_off":
        return True, reasons
    if merchant and owner:
        words = set(re.findall(r"[a-z]+", merchant.lower()))
        if words & owner and tx_type in {"eft_out", "payshap_out", "incoming_payment", "payshap_in", "instant_payment"}:
            reasons.append("Counterparty name matches yours; is this a transfer between your own accounts?")
    return False, reasons
