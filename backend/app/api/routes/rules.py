"""Your rules: what you have taught the app, applied to all past and future transactions."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics import rules as R
from app.analytics.categories import CATEGORIES
from app.api.auth import CurrentUser, get_current_user
from app.db import get_session
from app.ml import autolearn
from app.models import AuditLog, Transaction, UserRule

router = APIRouter(prefix="/rules", tags=["rules"])


class RuleIn(BaseModel):
    """Either point at a transaction ("do this for every payment like it") or give a text pattern."""

    action: str = Field(pattern="^(category|own_account|not_own_account)$")
    category: str | None = None
    transaction_id: str | None = None
    pattern: str | None = Field(None, max_length=100, description="Text to look for (at least 3 characters)")
    direction: str | None = Field(None, pattern="^(any|in|out)$")


def _out(rule: UserRule, used: int = 0) -> dict:
    return {
        "id": rule.id,
        "action": rule.action,
        "category": rule.category,
        "category_label": CATEGORIES[rule.category].label if rule.category in CATEGORIES else None,
        "match_type": rule.match_type,
        "pattern": rule.pattern,
        "label": rule.label,
        "direction": rule.direction,
        "source": rule.source,
        "transactions": used,
        "created_at": rule.created_at.isoformat() if rule.created_at else None,
        "description": describe(rule),
    }


def describe(rule: UserRule) -> str:
    """The rule in one plain sentence, e.g. "Payments to Zandi Spaza: Groceries." """
    name = rule.label
    if rule.match_type == "merchant":
        subject = {"out": f"Payments to {name}", "in": f"Money from {name}", "any": f"Anything with {name}"}[
            rule.direction
        ]
    elif rule.match_type == "contains":
        what = {"out": "Payments", "in": "Money in", "any": "Anything"}[rule.direction]
        subject = f'{what} mentioning "{name}"'
    else:
        subject = f"Anything matching your imported rule ({name})"
    if rule.action == "category":
        label = CATEGORIES[rule.category].label if rule.category in CATEGORIES else rule.category
        return f"{subject}: {label}."
    if rule.action == "own_account":
        return f"{subject}: a move between your own accounts."
    return f"{subject}: not your own account."


def _build(body: RuleIn, user: CurrentUser, session: Session) -> UserRule:
    """Turn the request into an unsaved rule, or explain what is wrong."""
    if body.action == "category" and body.category not in CATEGORIES:
        raise HTTPException(400, "Choose a valid category for this rule.")
    if body.transaction_id:
        tx = session.scalar(
            select(Transaction).where(Transaction.id == body.transaction_id, Transaction.user_id == user.id)
        )
        if tx is None:
            raise HTTPException(404, "Transaction not found")
        key = R.merchant_key(tx.merchant, tx.description)
        if len(key) < R.MIN_CONTAINS:
            raise HTTPException(400, "This transaction has no clear merchant to make a rule from.")
        direction = body.direction or ("in" if tx.amount_cents > 0 else "out")
        return UserRule(
            user_id=user.id,
            action=body.action,
            category=body.category if body.action == "category" else None,
            match_type="merchant",
            pattern=key,
            direction=direction,
            label=(tx.merchant or tx.description).strip()[:200],
        )
    text = (body.pattern or "").strip().lower()
    if len(text) < R.MIN_CONTAINS:
        raise HTTPException(
            400, f"A text rule needs at least {R.MIN_CONTAINS} characters, so it cannot match everything."
        )
    return UserRule(
        user_id=user.id,
        action=body.action,
        category=body.category if body.action == "category" else None,
        match_type="contains",
        pattern=text,
        direction=body.direction or "any",
        label=(body.pattern or "").strip(),
    )


@router.get("")
def list_rules(user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    counts = dict(
        session.execute(
            select(Transaction.rule_id, func.count())
            .where(Transaction.user_id == user.id, Transaction.rule_id.is_not(None))
            .group_by(Transaction.rule_id)
        ).all()
    )
    rules = R.user_rules(session, user.id)
    return {
        "rules": [_out(r, counts.get(r.id, 0)) for r in rules],
        "explanation": "Rules you taught the app. They apply to every past and future transaction that matches. "
        "A correction you make to one transaction still wins over a rule.",
    }


@router.post("/preview")
def preview_rule(
    body: RuleIn, user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)
) -> dict:
    """What a rule would change, before you save it."""
    rule = _build(body, user, session)
    count, examples = R.preview(session, user.id, rule)
    return {
        "would_change": count,
        "description": describe(rule),
        "examples": [
            {
                "id": t.id,
                "date": t.posting_date.isoformat(),
                "description": t.description,
                "amount_cents": t.amount_cents,
            }
            for t in examples
        ],
    }


@router.post("", status_code=201)
def create_rule(
    body: RuleIn,
    background: BackgroundTasks,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Save a rule (or update the one for the same pattern) and apply it now."""
    new = _build(body, user, session)
    existing = session.scalar(
        select(UserRule).where(
            UserRule.user_id == user.id,
            UserRule.match_type == new.match_type,
            UserRule.pattern == new.pattern,
            UserRule.direction == new.direction,
        )
    )
    before = None
    if existing:
        before = {"action": existing.action, "category": existing.category}
        existing.action, existing.category, existing.label = new.action, new.category, new.label
        rule = existing
    else:
        rule = new
        session.add(rule)
    session.flush()
    changed = R.apply_rules(session, user.id)
    session.add(
        AuditLog(
            user_id=user.id,
            entity="rule",
            entity_id=rule.id,
            action="update" if existing else "create",
            before=before,
            after={"description": describe(rule), "changed_transactions": changed},
        )
    )
    used = session.scalar(select(func.count()).where(Transaction.rule_id == rule.id)) or 0
    if changed:
        autolearn.schedule(background, user.id, "correction", session)
    return {"rule": _out(rule, used), "changed": changed}


@router.delete("/{rule_id}")
def delete_rule(
    rule_id: str,
    background: BackgroundTasks,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Delete a rule. Transactions it set go back to the built-in rules (or another rule that matches)."""
    rule = session.scalar(select(UserRule).where(UserRule.id == rule_id, UserRule.user_id == user.id))
    if rule is None:
        raise HTTPException(404, "Rule not found")
    rows = session.scalars(select(Transaction).where(Transaction.rule_id == rule.id)).all()
    for t in rows:
        R.release(t)  # before deleting: afterwards the link is gone and the rows could not be found
    text = describe(rule)
    session.delete(rule)
    session.flush()
    R.apply_rules(session, user.id, [t.id for t in rows])  # another rule may still match them
    changed = len(rows)
    session.add(
        AuditLog(
            user_id=user.id,
            entity="rule",
            entity_id=rule_id,
            action="delete",
            before={"description": text},
            after={"changed_transactions": changed},
        )
    )
    if changed:
        autolearn.schedule(background, user.id, "rule_removed", session)
    return {"deleted": rule_id, "changed": changed}
