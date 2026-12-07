"""A category classifier that learns from the rules and from the user's own corrections.

How it works, in plain words:

1. Training examples are transactions whose category we trust: every category the
   user set themselves (counted three times, because they are the ground truth),
   rows set by one of the user's rules (counted twice), and built-in rule
   categories with confidence 0.8 or more. Rows the model labelled
   earlier are never used for training, so it cannot learn from its own guesses.
2. Text features: letter groups (3 to 5 characters) from the merchant and the
   cleaned description, so "PNP Fam" and "Pick n Pay Family" share evidence.
   Other features: transaction type, money in or out, and amount size.
3. A logistic regression model is trained on 80% and tested on the other 20%.
   It must beat the "always guess the most common category" baseline and reach a
   minimum quality score, or it is rejected and nothing changes.
4. If the user has corrected enough rows, it is also scored on those alone,
   next to how the rules score on the same rows. That is the honest test of
   whether it learned something the rules did not know.
5. An accepted model only touches rows the rules were unsure about (confidence
   below 0.8), and only when its own probability is at least 0.85. Each change
   is marked for review so the user can see and undo it. User categories are
   never changed. Fees and own-account moves are never changed, because those
   come from hard facts, not guesses.

A caution on the scores: most training labels come from the rules, so the
holdout accuracy partly measures how well the model copies the rules. The
score on the user's own corrections is the one that shows real learning, and
the result says so when there are too few corrections to measure it.

The model is retrained on demand and not saved to disk. That keeps it in step
with the latest corrections and avoids storing pickled code.
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.categories import CATEGORIES, categorise
from app.ml.common import MIN, unavailable
from app.models import AuditLog, ModelRun, Transaction

log = logging.getLogger(__name__)

METHOD = "Machine learning: logistic regression on text and transaction features"
TRUSTED_RULE_CONFIDENCE = 0.8
APPLY_PROBABILITY = 0.85
USER_WEIGHT = 3.0  # a one-off correction
RULE_WEIGHT = 2.0  # a rule the user set: their intent, but applied broadly
WEIGHTS = {"user": USER_WEIGHT, "user_rule": RULE_WEIGHT}
MIN_MACRO_F1 = 0.6
MIN_USER_HOLDOUT = 20  # corrected rows needed before we report accuracy on corrections
PROTECTED_CATEGORIES = {"internal_transfer", "bank_fees", "interest"}
SEED = 42
MODEL_REASON = "category suggested by the learning model"


def _amount_band(cents: int) -> str:
    """Order of magnitude of the amount: helps tell R40 taxis from R4 000 rent."""
    rands = abs(cents) / 100
    return f"b{min(int(math.log10(rands + 1) * 2), 12)}"


def _text(merchant: str | None, normalized: str | None) -> str:
    return f"{merchant or ''} | {normalized or ''}".lower()


def build_features(rows: list[Transaction]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "text": [_text(t.merchant, t.normalized_description) for t in rows],
            "tx_type": [t.tx_type for t in rows],
            "direction": [t.direction for t in rows],
            "band": [_amount_band(t.amount_cents) for t in rows],
        }
    )


def make_pipeline() -> Pipeline:
    features = ColumnTransformer(
        [
            ("text", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True), "text"),
            ("cat", OneHotEncoder(handle_unknown="ignore"), ["tx_type", "direction", "band"]),
        ]
    )
    model = LogisticRegression(max_iter=2000, C=5.0, class_weight="balanced")
    return Pipeline([("features", features), ("model", model)])


@dataclass
class TrainingSet:
    rows: list[Transaction]
    labels: list[str]
    weights: list[float]
    from_user: list[bool]
    dropped_classes: dict[str, int] = field(default_factory=dict)


def training_set(session: Session, user_id: str) -> TrainingSet:
    candidates = session.scalars(
        select(Transaction).where(Transaction.user_id == user_id, Transaction.category.is_not(None))
    ).all()
    chosen = [
        t
        for t in candidates
        if t.category in CATEGORIES
        and (
            t.category_source in ("user", "user_rule")
            or (t.category_source == "rule" and (t.category_confidence or 0) >= TRUSTED_RULE_CONFIDENCE)
        )
    ]
    counts = Counter(t.category for t in chosen)
    dropped = {c: n for c, n in counts.items() if n < MIN.classifier_per_class}
    chosen = [t for t in chosen if t.category not in dropped]
    return TrainingSet(
        rows=chosen,
        labels=[t.category for t in chosen],
        weights=[WEIGHTS.get(t.category_source, 1.0) for t in chosen],
        from_user=[t.category_source == "user" for t in chosen],
        dropped_classes=dropped,
    )


def _rule_prediction(t: Transaction) -> str:
    return categorise(
        description=t.description,
        merchant=t.merchant,
        amount_cents=t.amount_cents,
        tx_type=t.tx_type,
        bank_category=t.bank_category,
        is_internal_transfer=False,
        is_fee=t.is_fee,
    ).category


def evaluate(ts: TrainingSet) -> dict:
    """Hold out 20%, train on the rest, and compare with the baselines."""
    idx = np.arange(len(ts.rows))
    labels = np.array(ts.labels)
    # Stratify so every category appears in both parts.
    test_size = max(0.2, (len(set(ts.labels)) + 1) / len(idx))
    train_idx, test_idx = train_test_split(idx, test_size=test_size, random_state=SEED, stratify=labels)
    x = build_features(ts.rows)
    pipe = make_pipeline()
    pipe.fit(x.iloc[train_idx], labels[train_idx], model__sample_weight=np.array(ts.weights)[train_idx])
    pred = pipe.predict(x.iloc[test_idx])
    truth = labels[test_idx]
    majority = Counter(labels[train_idx]).most_common(1)[0][0]
    result = {
        "holdout_rows": int(len(test_idx)),
        "accuracy": round(float(accuracy_score(truth, pred)), 3),
        "macro_f1": round(float(f1_score(truth, pred, average="macro", zero_division=0)), 3),
        "baseline_accuracy": round(float(np.mean(truth == majority)), 3),
        "baseline": f"always guess '{majority}'",
    }
    user_test = [i for i in test_idx if ts.from_user[i]]
    if len(user_test) >= MIN_USER_HOLDOUT:
        user_pred = pipe.predict(x.iloc[user_test])
        rule_pred = [_rule_prediction(ts.rows[i]) for i in user_test]
        user_truth = labels[user_test]
        result["on_your_corrections"] = {
            "rows": len(user_test),
            "model_accuracy": round(float(np.mean(user_pred == user_truth)), 3),
            "rules_accuracy": round(float(np.mean(np.array(rule_pred) == user_truth)), 3),
        }
    return result


def _accepted(metrics: dict) -> tuple[bool, str]:
    if metrics["accuracy"] <= metrics["baseline_accuracy"]:
        return False, "It did no better than always guessing the most common category."
    if metrics["macro_f1"] < MIN_MACRO_F1:
        return False, f"Its quality score ({metrics['macro_f1']}) is below the minimum of {MIN_MACRO_F1}."
    yours = metrics.get("on_your_corrections")
    if yours and yours["model_accuracy"] < yours["rules_accuracy"]:
        return False, "On the rows you corrected, it did worse than the rules."
    return True, "It beat the baseline and met the quality bar."


def train_and_apply(session: Session, user_id: str, dry_run: bool = False, trigger: str = "manual") -> dict:
    """Train, evaluate and (if trusted) re-categorise uncertain rows. Records a ModelRun.

    trigger: "manual" (the Learn button), "upload" or "correction" (automatic, see autolearn.py).
    The run is dated when it starts, so anything added while it trains counts as new next time.
    """
    started = datetime.now(UTC)
    ts = training_set(session, user_id)
    classes = len(set(ts.labels))
    user_rows = sum(ts.from_user)
    if len(ts.rows) < MIN.classifier_rows or classes < MIN.classifier_classes:
        run = ModelRun(
            user_id=user_id,
            kind="category_classifier",
            status="insufficient_data",
            samples=len(ts.rows),
            metrics={"trigger": trigger},
            created_at=started,
        )
        session.add(run)
        return {
            **unavailable(
                METHOD,
                f"There are {len(ts.rows)} trusted examples across {classes} categories.",
                f"The model needs at least {MIN.classifier_rows} examples across {MIN.classifier_classes} categories.",
            ),
            "status": "insufficient_data",
        }

    metrics = evaluate(ts)
    ok, why = _accepted(metrics)
    metrics.update(
        {
            "training_rows": len(ts.rows),
            "your_corrections_used": user_rows,
            "categories_learned": classes,
            "categories_too_rare": ts.dropped_classes,
            "trigger": trigger,
        }
    )
    changes: list[dict] = []
    if ok:
        changes = _apply(session, user_id, ts, dry_run)
    run = ModelRun(
        user_id=user_id,
        kind="category_classifier",
        status="accepted" if ok else "rejected",
        samples=len(ts.rows),
        metrics=metrics,
        applied=0 if dry_run else len(changes),
        created_at=started,
    )
    session.add(run)
    if changes and not dry_run:
        session.add(
            AuditLog(
                user_id=user_id,
                entity="transactions",
                entity_id="bulk",
                action="ml_recategorise",
                before=None,
                after={"changed": len(changes), "model": "category_classifier"},
            )
        )
    log.info("classifier user=%s status=%s rows=%d changed=%d", user_id, run.status, len(ts.rows), len(changes))
    return {
        "available": True,
        "method": METHOD,
        "status": run.status,
        "accepted": ok,
        "verdict": why,
        "metrics": metrics,
        "dry_run": dry_run,
        "changed": len(changes),
        "changes": changes[:50],
        "explanation": _explain(ok, why, metrics, len(changes), dry_run),
    }


def _apply(session: Session, user_id: str, ts: TrainingSet, dry_run: bool) -> list[dict]:
    """Retrain on all trusted rows, then relabel uncertain rule rows and refresh earlier model rows."""
    pipe = make_pipeline()
    pipe.fit(build_features(ts.rows), np.array(ts.labels), model__sample_weight=np.array(ts.weights))
    targets = [
        t
        for t in session.scalars(select(Transaction).where(Transaction.user_id == user_id)).all()
        if t.category_source not in ("user", "user_rule")
        and not t.is_internal_transfer
        and not t.is_fee
        and t.category not in PROTECTED_CATEGORIES
        and (t.category_source == "model" or (t.category_confidence or 0) < TRUSTED_RULE_CONFIDENCE)
    ]
    if not targets:
        return []
    proba = pipe.predict_proba(build_features(targets))
    classes = pipe.classes_
    changes = []
    for t, p in zip(targets, proba, strict=True):
        best = int(np.argmax(p))
        category, confidence = str(classes[best]), round(float(p[best]), 3)
        if category in PROTECTED_CATEGORIES:
            continue
        # Money in must stay an income category and money out must not become one.
        if (t.amount_cents > 0) != (CATEGORIES[category].group == "income"):
            continue
        if confidence < APPLY_PROBABILITY or category == t.category:
            continue
        changes.append(
            {"id": t.id, "description": t.description, "from": t.category, "to": category, "confidence": confidence}
        )
        if not dry_run:
            t.category, t.category_source, t.category_confidence = category, "model", confidence
            t.needs_review = True
            t.review_reasons = [*(r for r in (t.review_reasons or []) if r != MODEL_REASON), MODEL_REASON]
    return changes


def _explain(ok: bool, why: str, m: dict, changed: int, dry_run: bool) -> str:
    score = (
        f"On transactions it had not seen, it picked the right category {round(m['accuracy'] * 100)}% of the time, "
        f"against {round(m['baseline_accuracy'] * 100)}% for the simple baseline."
    )
    yours = m.get("on_your_corrections")
    if yours:
        score += (
            f" On your own corrections it was right {round(yours['model_accuracy'] * 100)}% of the time; "
            f"the rules managed {round(yours['rules_accuracy'] * 100)}%."
        )
    if not yours:
        score += (
            " Most of what it learned from comes from the rules, so this score partly measures how well it copies "
            f"them. Correct at least {MIN_USER_HOLDOUT * 5} transactions and it can be tested on your own choices."
        )
    if not ok:
        return f"The model was not used. {why} {score} Your categories are unchanged."
    verb = "would change" if dry_run else "changed"
    return (
        f"The model was trusted. {score} It {verb} {changed} transactions the rules were unsure about, "
        "and marked each one for your review. Categories you set yourself are never changed."
    )


def last_run(session: Session, user_id: str) -> ModelRun | None:
    return session.scalar(
        select(ModelRun)
        .where(ModelRun.user_id == user_id, ModelRun.kind == "category_classifier")
        .order_by(ModelRun.created_at.desc())
        .limit(1)
    )
