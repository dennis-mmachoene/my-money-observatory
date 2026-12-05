"""Your data: summary, audit trail, export and deletion."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app import account
from app.api.auth import CurrentUser, get_current_user
from app.api.security import rate_limit
from app.db import get_session
from app.models import AuditLog

router = APIRouter(prefix="/account", tags=["account"])


@router.get("")
def summary(user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    """What is stored about you, counted per table."""
    return {
        "user_id": user.id,
        "email": user.email,
        "stored_rows": account.counts(session, user.id),
        "explanation": "These are all the records kept about you. You can download them or delete them at any time. "
        "Uploaded statement files are never stored: only the transactions read from them.",
    }


@router.get("/audit")
def audit_trail(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Every change made to your data, newest first."""
    base = select(AuditLog).where(AuditLog.user_id == user.id)
    total = session.scalar(select(func.count()).select_from(base.subquery()))
    rows = session.scalars(base.order_by(desc(AuditLog.created_at), desc(AuditLog.id)).limit(limit).offset(offset))
    return {
        "total": total,
        "items": [
            {
                "id": r.id,
                "at": r.created_at.isoformat(),
                "entity": r.entity,
                "entity_id": r.entity_id,
                "action": r.action,
                "before": r.before,
                "after": r.after,
            }
            for r in rows
        ],
    }


@router.get("/export", dependencies=[Depends(rate_limit("exports"))])
def export(
    format: str = Query("json", pattern="^(json|csv)$"),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    """Download everything stored about you, as JSON or as a zip of CSV files."""
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    if format == "csv":
        body, media, name = (
            account.export_csv_zip(session, user.id),
            "application/zip",
            f"money-observatory-{stamp}.zip",
        )
    else:
        body, media, name = account.export_json(session, user.id), "application/json", f"money-observatory-{stamp}.json"
    session.add(
        AuditLog(user_id=user.id, entity="account", entity_id=user.id, action="export", after={"format": format})
    )
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


class DeleteRequest(BaseModel):
    confirm: str


@router.delete("")
def delete_account_data(
    body: DeleteRequest,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    """Permanently delete all your data. Send {"confirm": "delete all my data"}."""
    if body.confirm.strip().lower() != account.DELETE_CONFIRMATION:
        raise HTTPException(400, f'To confirm, send {{"confirm": "{account.DELETE_CONFIRMATION}"}}')
    removed = account.delete_everything(session, user.id)
    return {
        "deleted": removed,
        "explanation": "All your transactions, imports, accounts, model results and history were permanently deleted. "
        "This cannot be undone. Your sign-in account is managed by Supabase and is deleted separately.",
    }
