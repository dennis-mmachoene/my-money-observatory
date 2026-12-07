"""Automatic learning: the category model retrains by itself.

Nobody has to press a button. The model learns again:
  * after an upload that added new transactions, and
  * after you have corrected a few categories (one at a time, or with a rule), and
  * after you delete a rule, so the model forgets what that rule taught it.

It runs in the background after the response is sent, so uploads and corrections
stay fast. The usual safety rules still apply (see classifier.py): the model is
tested on your past data and only used if it beats the built-in rules, it only
changes rows the rules were unsure about, and it never touches a category you set.

Several uploads in a row do not start several trainings that trip over each other.
Each person's runs take turns (a Postgres advisory lock, so this also holds with
more than one server process), and a run only starts if something is new since
the last one began. So eight uploads in a row lead to one or two trainings, and
no upload is missed.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import session_scope
from app.ml import classifier
from app.models import Transaction

log = logging.getLogger(__name__)

CORRECTIONS_TO_LEARN = 5  # corrected rows since the last run that make it worth learning again
LOCK_WAIT = "60s"  # how long a run waits for another run of the same person to finish
TRIGGERS = ("upload", "correction", "rule_removed")
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _since(session: Session, user_id: str) -> datetime:
    run = classifier.last_run(session, user_id)
    return run.created_at if run is not None else EPOCH


def new_rows(session: Session, user_id: str, since: datetime) -> int:
    return int(
        session.scalar(select(func.count()).where(Transaction.user_id == user_id, Transaction.created_at > since)) or 0
    )


def corrections(session: Session, user_id: str, since: datetime) -> int:
    return int(
        session.scalar(
            select(func.count()).where(
                Transaction.user_id == user_id,
                Transaction.category_source.in_(("user", "user_rule")),
                Transaction.updated_at > since,
            )
        )
        or 0
    )


def worth_learning(session: Session, user_id: str, trigger: str) -> bool:
    """Is there something new since the last run began?"""
    since = _since(session, user_id)
    if trigger == "upload":
        return new_rows(session, user_id, since) > 0
    if trigger == "rule_removed":
        return True
    return corrections(session, user_id, since) >= CORRECTIONS_TO_LEARN


def learn(user_id: str, trigger: str) -> dict | None:
    """Background task. Returns the training result, or None if nothing ran. Never raises."""
    if trigger not in TRIGGERS or not get_settings().auto_learn:
        return None
    try:
        with session_scope() as session:
            # Take turns per person. Held until this transaction ends.
            session.execute(text(f"SET LOCAL lock_timeout = '{LOCK_WAIT}'"))
            session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"learn:{user_id}"})
            if not worth_learning(session, user_id, trigger):
                return None
            result = classifier.train_and_apply(session, user_id, trigger=trigger)
            log.info("autolearn user=%s trigger=%s status=%s", user_id, trigger, result.get("status"))
            return result
    except Exception:  # a background task must never take the server down; the next trigger tries again
        log.exception("autolearn failed user=%s trigger=%s", user_id, trigger)
        return None


def schedule(background, user_id: str, trigger: str, session: Session | None = None) -> None:
    """Queue a learning run for after the response. Commits first, so the run sees the change."""
    if not get_settings().auto_learn:
        return
    if session is not None:
        session.commit()
    background.add_task(learn, user_id, trigger)
