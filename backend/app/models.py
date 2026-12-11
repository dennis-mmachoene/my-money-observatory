"""Relational schema.

Design rules:
- Money is BIGINT cents.
- Every table that holds user data has user_id, and every query filters by it
  (and in Supabase, row level security enforces it too; see docs/SECURITY.md).
- Raw account numbers are never stored; only a masked form and a hash.
- Transactions are never deleted because a newer statement omits them.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(UTC)


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("user_id", "account_key", name="uq_account_user_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    bank: Mapped[str] = mapped_column(String(40))
    account_key: Mapped[str] = mapped_column(String(64))  # sha256 of bank+number
    account_mask: Mapped[str] = mapped_column(String(20))  # e.g. ******1234
    account_holder: Mapped[str | None] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3), default="ZAR")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ImportRecord(Base):
    __tablename__ = "imports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    account_id: Mapped[str | None] = mapped_column(ForeignKey("accounts.id"))
    filename: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64), index=True)
    source_type: Mapped[str] = mapped_column(String(10))
    bank: Mapped[str] = mapped_column(String(40))
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="processing")  # processing|completed|failed
    rows_extracted: Mapped[int] = mapped_column(Integer, default=0)
    rows_inserted: Mapped[int] = mapped_column(Integer, default=0)
    rows_duplicate: Mapped[int] = mapped_column(Integer, default=0)
    rows_enriched: Mapped[int] = mapped_column(Integer, default=0)
    rows_skipped: Mapped[int] = mapped_column(Integer, default=0)
    rows_possible_duplicate: Mapped[int] = mapped_column(Integer, default=0)
    rows_needing_review: Mapped[int] = mapped_column(Integer, default=0)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("user_id", "fingerprint", name="uq_tx_user_fingerprint"),
        Index("ix_tx_user_date", "user_id", "posting_date"),
        Index("ix_tx_user_dup", "user_id", "account_id", "posting_date", "amount_cents"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    posting_date: Mapped[date] = mapped_column(Date)
    transaction_at: Mapped[datetime | None] = mapped_column(DateTime)
    description: Mapped[str] = mapped_column(String(500))
    original_description: Mapped[str | None] = mapped_column(String(500))
    normalized_description: Mapped[str] = mapped_column(String(500))
    merchant: Mapped[str | None] = mapped_column(String(200), index=True)
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    balance_cents: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="ZAR")
    direction: Mapped[str] = mapped_column(String(3))
    is_fee: Mapped[bool] = mapped_column(Boolean, default=False)
    tx_type: Mapped[str] = mapped_column(String(40), index=True)
    bank_parent_category: Mapped[str | None] = mapped_column(String(80))
    bank_category: Mapped[str | None] = mapped_column(String(80))
    # Filled by the classifier (Phase 3) or by the user. User value always wins.
    category: Mapped[str | None] = mapped_column(String(80), index=True)
    category_source: Mapped[str | None] = mapped_column(String(20))  # rule|model|user_rule|user
    category_confidence: Mapped[float | None] = mapped_column()
    is_internal_transfer: Mapped[bool] = mapped_column(Boolean, default=False)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    review_reasons: Mapped[list] = mapped_column(JSON, default=list)
    user_note: Mapped[str | None] = mapped_column(Text)
    user_flag: Mapped[str | None] = mapped_column(String(20))  # suspicious|unfamiliar
    best_source: Mapped[str] = mapped_column(String(10))
    # The user rule that last set this row's category or transfer status, if any.
    rule_id: Mapped[str | None] = mapped_column(ForeignKey("user_rules.id", ondelete="SET NULL"), index=True)
    first_import_id: Mapped[str] = mapped_column(ForeignKey("imports.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    sources: Mapped[list[TransactionSource]] = relationship(back_populates="transaction")


class TransactionSource(Base):
    """Lineage: every import that contained this transaction, and where."""

    __tablename__ = "transaction_sources"
    __table_args__ = (UniqueConstraint("transaction_id", "import_id", name="uq_txsrc"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[str] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"))
    import_id: Mapped[str] = mapped_column(ForeignKey("imports.id", ondelete="CASCADE"), index=True)
    source_row: Mapped[int] = mapped_column(Integer)

    transaction: Mapped[Transaction] = relationship(back_populates="sources")


class PossibleDuplicate(Base):
    """Rows that look like an existing transaction but are not provably the same.

    They ARE inserted (we never silently drop money movements), and the pair is
    recorded here for the user to confirm or dismiss.
    """

    __tablename__ = "possible_duplicates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    import_id: Mapped[str] = mapped_column(ForeignKey("imports.id", ondelete="CASCADE"))
    transaction_id: Mapped[str] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"))
    existing_transaction_id: Mapped[str] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"))
    reason: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|confirmed|dismissed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditLog(Base):
    """Append-only record of every change a person makes to their data."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(40))
    before: Mapped[dict | None] = mapped_column(JSON)
    after: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ModelRun(Base):
    """One training or evaluation run of a machine learning model, with its scores.

    Models are retrained on demand from the user's own data and are not stored
    as files. This table keeps the evidence: how much data, how well it scored
    against a simple baseline, and whether it was trusted enough to be used.
    """

    __tablename__ = "ml_model_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    kind: Mapped[str] = mapped_column(String(40))  # category_classifier
    status: Mapped[str] = mapped_column(String(20))  # accepted|rejected|insufficient_data
    samples: Mapped[int] = mapped_column(Integer, default=0)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    applied: Mapped[int] = mapped_column(Integer, default=0)  # rows the model changed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AnomalyFeedback(Base):
    """The user's verdict on something flagged as unusual, so it is not raised again."""

    __tablename__ = "anomaly_feedback"
    __table_args__ = (UniqueConstraint("user_id", "anomaly_key", name="uq_anomaly_feedback"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    anomaly_key: Mapped[str] = mapped_column(String(120))  # tx:<id> or spike:<category>:<month>
    status: Mapped[str] = mapped_column(String(20))  # dismissed|confirmed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class UserRule(Base):
    """A rule the user taught the app, such as "payments to X are groceries" or "X is my own account".

    Rules are applied to every past and future transaction that matches. A correction to a single
    transaction still wins over a rule. Rules replace the old git-ignored local_rules.json file.
    """

    __tablename__ = "user_rules"
    __table_args__ = (UniqueConstraint("user_id", "match_type", "pattern", "direction", name="uq_user_rule"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    action: Mapped[str] = mapped_column(String(20))  # category|own_account|not_own_account
    category: Mapped[str | None] = mapped_column(String(80))  # for action=category
    match_type: Mapped[str] = mapped_column(String(10))  # merchant|contains|regex (regex: imported only)
    pattern: Mapped[str] = mapped_column(String(200))  # lower case
    direction: Mapped[str] = mapped_column(String(3), default="any")  # any|in|out
    label: Mapped[str] = mapped_column(String(200))  # how to show it, e.g. the merchant as written
    source: Mapped[str] = mapped_column(String(10), default="user")  # user|imported
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class Conversation(Base):
    """A conversation with the analyst (Phase 6)."""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    title: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ConversationMessage(Base):
    """One question or answer. Answers are stored with real names; Claude only ever saw aliases."""

    __tablename__ = "conversation_messages"
    __table_args__ = (Index("ix_conversation_messages_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(String(36))
    role: Mapped[str] = mapped_column(String(10))  # user|assistant
    text: Mapped[str] = mapped_column(Text)
    figures: Mapped[list] = mapped_column(JSON, default=list)  # rand amounts the tools produced for this answer
    unchecked: Mapped[list] = mapped_column(JSON, default=list)  # amounts in the answer that no tool produced
    tools_used: Mapped[list] = mapped_column(JSON, default=list)
    charts: Mapped[list] = mapped_column(JSON, default=list)  # drawn from figures the app computed
    goals_saved: Mapped[list] = mapped_column(JSON, default=list)  # goals this answer saved
    model: Mapped[str | None] = mapped_column(String(60))
    tokens: Mapped[int] = mapped_column(Integer, default=0)  # counts towards the daily allowance
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AiUsage(Base):
    """Tokens used by one call to the AI, saved the moment the call ends (even if the answer fails)."""

    __tablename__ = "ai_usage"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    model: Mapped[str] = mapped_column(String(60))
    tokens: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class Goal(Base):
    """A money goal the person stated to the analyst. Kept between conversations; deletable."""

    __tablename__ = "goals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    text: Mapped[str] = mapped_column(String(200))
    # Goals the analyst suggests wait for the person to confirm them; only confirmed goals guide answers.
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
