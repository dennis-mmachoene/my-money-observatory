"""The analyst: ask questions about your money in plain words (Phase 6).

Claude answers by calling read-only tools over your own data. It never sees
people's names or raw statement descriptions, and every rand amount in an answer
is checked against what the tools produced. See app/ai/ and docs/ANALYST.md.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import agent
from app.api.auth import CurrentUser, get_current_user
from app.api.security import rate_limit
from app.config import Settings, get_settings
from app.db import get_session
from app.models import AuditLog, Conversation, ConversationMessage

log = logging.getLogger(__name__)
router = APIRouter(prefix="/analyst", tags=["analyst"])
DISCLAIMER = "Educational analysis of your own data. Not financial, investment or tax advice."


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    conversation_id: str | None = Field(None, max_length=36)


def get_client(settings: Settings = Depends(get_settings)) -> agent.Client:
    """The Anthropic client. Tests replace this dependency with a fake."""
    try:
        return agent.make_client(settings)
    except agent.NotConfigured as exc:
        raise HTTPException(503, str(exc)) from exc


def _message(m: ConversationMessage) -> dict:
    return {
        "id": m.id,
        "role": m.role,
        "text": m.text,
        "unchecked": m.unchecked or [],
        "tools_used": m.tools_used or [],
        "created_at": m.created_at.isoformat(),
    }


def _conversation(session: Session, user_id: str, conversation_id: str) -> Conversation:
    conv = session.scalar(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id)
    )
    if conv is None:
        raise HTTPException(404, "Conversation not found")
    return conv


@router.get("/status")
def status(
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict:
    used = agent.tokens_used_today(session, user.id)
    return {
        "configured": settings.analyst_configured,
        "model": settings.anthropic_model if settings.analyst_configured else None,
        "daily_allowance_used_pct": min(100, round(100 * used / settings.ai_daily_token_budget))
        if settings.ai_daily_token_budget
        else 100,
        "disclaimer": DISCLAIMER,
    }


@router.get("/conversations")
def list_conversations(user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)) -> dict:
    rows = session.scalars(
        select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).limit(50)
    ).all()
    return {"conversations": [{"id": c.id, "title": c.title, "updated_at": c.updated_at.isoformat()} for c in rows]}


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str, user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)
) -> dict:
    conv = _conversation(session, user.id, conversation_id)
    rows = session.scalars(
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == conv.id)
        .order_by(ConversationMessage.id)
    ).all()
    return {"id": conv.id, "title": conv.title, "messages": [_message(m) for m in rows], "disclaimer": DISCLAIMER}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str, user: CurrentUser = Depends(get_current_user), session: Session = Depends(get_session)
) -> dict:
    conv = _conversation(session, user.id, conversation_id)
    session.query(ConversationMessage).filter(ConversationMessage.conversation_id == conv.id).delete()
    session.delete(conv)
    # The audit entry records that a conversation was deleted, not what was in it.
    session.add(AuditLog(user_id=user.id, entity="conversation", entity_id=conv.id, action="delete"))
    return {"deleted": conv.id}


@router.post("/ask", dependencies=[Depends(rate_limit("questions"))])
def ask(
    body: Question,
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    client: agent.Client = Depends(get_client),
) -> dict:
    if body.conversation_id:
        conv = _conversation(session, user.id, body.conversation_id)
    else:
        conv = Conversation(user_id=user.id, title="")
        session.add(conv)
        session.flush()
    try:
        turn = agent.ask(session, user.id, conv, body.question, client, settings)
    except agent.BudgetExceeded as exc:
        raise HTTPException(429, str(exc)) from exc
    except agent.AnalystError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # the Anthropic API failed; the details go to the log only
        if exc.__class__.__module__.startswith("anthropic"):
            log.warning("analyst call failed: %s", exc.__class__.__name__)
            raise HTTPException(502, "Claude could not be reached just now. Try again in a minute.") from exc
        raise
    return {
        "conversation_id": conv.id,
        "title": conv.title,
        "message": _message(turn.message),
        "disclaimer": DISCLAIMER,
    }
