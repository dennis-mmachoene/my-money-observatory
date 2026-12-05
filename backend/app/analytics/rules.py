"""Rules the user teaches the app, applied to every past and future transaction.

Order of authority for a transaction's category:
    1. the user's correction of that one transaction   (category_source = "user")
    2. the user's rules, from this module               (category_source = "user_rule")
    3. the learning model                               (category_source = "model")
    4. the built-in rules                               (category_source = "rule")

A rule matches in one of three ways:
    merchant  the transaction's merchant, numbers removed, equals the pattern. Made when the user
              says "always do this for payments to X"; precise, so it never catches strangers.
    contains  the pattern appears in the description or merchant (at least 3 characters).
    regex     a regular expression; only from the one-time import of the old local_rules.json,
              never from the API, so nobody can submit a pathological pattern.

A rule does one of three things:
    category         set a category
    own_account      mark as a move between the user's own accounts
    not_own_account  answer "no" to "is this your own account?" so the question stops

Every rule carries a direction (any, in, out). A category rule never puts money coming in into a
spending category, or the reverse.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.categories import CATEGORIES, categorise
from app.models import Transaction, UserRule

log = logging.getLogger(__name__)

ACTIONS = ("category", "own_account", "not_own_account")
MATCH_ORDER = {"merchant": 0, "contains": 1, "regex": 2}  # most specific first
MIN_CONTAINS = 3
_DIGITS = re.compile(r"\d+")
_SPACES = re.compile(r"\s+")

# Review questions a rule answers (shared with the transaction editor).
CATEGORY_QUESTIONS = ("Category could not be worked out", "category suggested by the learning model")
TRANSFER_QUESTIONS = ("is this a transfer between your own accounts",)


def merchant_key(merchant: str | None, description: str | None) -> str:
    """The merchant as a stable key: lower case, numbers removed, spaces tidied."""
    text = (merchant or description or "").lower()
    return _SPACES.sub(" ", _DIGITS.sub("", text)).strip(" .-*")


def _text(t: Transaction) -> str:
    return f"{t.description or ''} {t.merchant or ''}".lower()


@lru_cache(maxsize=256)
def _regex(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.IGNORECASE)


def matches(rule: UserRule, t: Transaction) -> bool:
    if rule.direction == "in" and t.amount_cents <= 0:
        return False
    if rule.direction == "out" and t.amount_cents >= 0:
        return False
    if rule.match_type == "merchant":
        return merchant_key(t.merchant, t.description) == rule.pattern
    if rule.match_type == "contains":
        return rule.pattern in _text(t)
    if rule.match_type == "regex":
        return bool(_regex(rule.pattern).search(_text(t)))
    return False


def fits(rule: UserRule, t: Transaction) -> bool:
    """A category rule only applies where the category makes sense for the money's direction."""
    if rule.action != "category" or rule.category == "internal_transfer":
        return True
    is_income = CATEGORIES[rule.category].group == "income"
    return is_income == (t.amount_cents > 0)


def settle(t: Transaction, questions: tuple[str, ...]) -> None:
    """Remove review reasons that an answer settles; keep any others (such as a possible duplicate)."""
    remaining = [r for r in (t.review_reasons or []) if not any(q in r for q in questions)]
    if remaining != (t.review_reasons or []):
        t.review_reasons = remaining
        t.needs_review = bool(remaining)


def builtin(t: Transaction, is_internal_transfer: bool | None = None) -> None:
    """Put a row back on the built-in rules (used when a rule no longer applies)."""
    result = categorise(
        description=t.description,
        merchant=t.merchant,
        amount_cents=t.amount_cents,
        tx_type=t.tx_type,
        bank_category=t.bank_category,
        is_internal_transfer=t.is_internal_transfer if is_internal_transfer is None else is_internal_transfer,
        is_fee=t.is_fee,
    )
    t.category, t.category_source, t.category_confidence = result.category, "rule", result.confidence


def release(t: Transaction) -> None:
    """Detach a row from its rule: whatever the rule set goes back to the built-in rules."""
    t.rule_id = None
    if t.category_source == "user_rule":
        if t.category == "internal_transfer":
            t.is_internal_transfer = False
        builtin(t)


def _snapshot(t: Transaction) -> tuple:
    return (t.category, t.category_source, t.is_internal_transfer, t.rule_id, t.needs_review)


def _apply_one(rule: UserRule, t: Transaction) -> None:
    if rule.action == "own_account" or (rule.action == "category" and rule.category == "internal_transfer"):
        t.is_internal_transfer = True
        t.category, t.category_source, t.category_confidence = "internal_transfer", "user_rule", 1.0
        settle(t, TRANSFER_QUESTIONS + CATEGORY_QUESTIONS)
    elif rule.action == "category":
        if t.is_internal_transfer and t.category_source != "user_rule":
            t.is_internal_transfer = False  # the user says what this money is, so it is not an own-account move
        t.category, t.category_source, t.category_confidence = rule.category, "user_rule", 1.0
        settle(t, CATEGORY_QUESTIONS)
    elif rule.action == "not_own_account":
        if t.is_internal_transfer or t.category == "internal_transfer":
            t.is_internal_transfer = False
            builtin(t, is_internal_transfer=False)
        settle(t, TRANSFER_QUESTIONS)
    t.rule_id = rule.id


def ordered(rules: Iterable[UserRule]) -> list[UserRule]:
    """Most specific first; among equals, the newest wins."""
    return sorted(rules, key=lambda r: (MATCH_ORDER.get(r.match_type, 9), -r.created_at.timestamp()))


def _not_hand_corrected(user_id: str):
    """The user's transactions that rules may change: all but those corrected one by one."""
    return select(Transaction).where(
        Transaction.user_id == user_id, Transaction.category_source.is_distinct_from("user")
    )


def user_rules(session: Session, user_id: str) -> list[UserRule]:
    return ordered(session.scalars(select(UserRule).where(UserRule.user_id == user_id)).all())


def first_match(rules: list[UserRule], t: Transaction) -> UserRule | None:
    return next((r for r in rules if matches(r, t) and fits(r, t)), None)


def apply_rules(session: Session, user_id: str, transaction_ids: Iterable[str] | None = None) -> int:
    """Apply the user's rules to their transactions (or just the given ones). Returns how many changed.

    Rows the user corrected one by one are never touched. A row that a rule set earlier but that no
    rule matches any more goes back to the built-in rules.
    """
    rules = user_rules(session, user_id)
    stmt = _not_hand_corrected(user_id)
    if transaction_ids is not None:
        ids = list(transaction_ids)
        if not ids:
            return 0
        stmt = stmt.where(Transaction.id.in_(ids))
    changed = 0
    for t in session.scalars(stmt):
        before = _snapshot(t)
        rule = first_match(rules, t) if rules else None
        if rule is not None:
            _apply_one(rule, t)
        elif t.rule_id is not None:
            release(t)
        if _snapshot(t) != before:
            changed += 1
    log.info("user rules user=%s rules=%d changed=%d", user_id, len(rules), changed)
    return changed


def preview(session: Session, user_id: str, rule: UserRule) -> tuple[int, list[Transaction]]:
    """How many transactions a rule would change, with a few examples. Nothing is saved."""
    stmt = _not_hand_corrected(user_id)
    hits = []
    for t in session.scalars(stmt):
        if not (matches(rule, t) and fits(rule, t)):
            continue
        if rule.action == "category" and t.category == rule.category and t.category_source == "user_rule":
            continue
        if rule.action == "own_account" and t.is_internal_transfer and t.category_source == "user_rule":
            continue
        hits.append(t)
    hits.sort(key=lambda t: t.posting_date, reverse=True)
    return len(hits), hits[:5]
