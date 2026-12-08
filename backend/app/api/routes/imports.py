"""Statement upload and import history."""

from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.auth import CurrentUser, get_current_user
from app.api.security import rate_limit
from app.config import Settings, get_settings
from app.db import get_session
from app.etl.service import ALLOWED_EXTENSIONS, StatementImportError, import_statement
from app.ml import autolearn
from app.models import ImportRecord

log = logging.getLogger(__name__)
router = APIRouter(prefix="/imports", tags=["imports"])


class ImportOut(BaseModel):
    id: str
    filename: str
    source_type: str
    status: str
    period_start: str | None
    period_end: str | None
    rows_extracted: int
    rows_inserted: int
    rows_duplicate: int
    rows_enriched: int
    rows_skipped: int
    rows_possible_duplicate: int
    rows_needing_review: int
    warnings: list[str]
    error: str | None
    created_at: str

    @classmethod
    def of(cls, r: ImportRecord) -> ImportOut:
        return cls(
            id=r.id,
            filename=r.filename,
            source_type=r.source_type,
            status=r.status,
            period_start=r.period_start.isoformat() if r.period_start else None,
            period_end=r.period_end.isoformat() if r.period_end else None,
            rows_extracted=r.rows_extracted,
            rows_inserted=r.rows_inserted,
            rows_duplicate=r.rows_duplicate,
            rows_enriched=r.rows_enriched,
            rows_skipped=r.rows_skipped,
            rows_possible_duplicate=r.rows_possible_duplicate,
            rows_needing_review=r.rows_needing_review,
            warnings=r.warnings or [],
            error=r.error,
            created_at=r.created_at.isoformat(),
        )


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit("uploads"))])
def upload_statement(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    user: CurrentUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    name = file.filename or "statement"
    if not any(name.lower().endswith(ext) for ext in ALLOWED_EXTENSIONS):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a .csv or .pdf statement")
    limit = settings.max_upload_mb * 1024 * 1024
    # A plain (not async) route: FastAPI runs it in a worker thread, so reading a big PDF does not
    # stop the API answering everyone else. Read with a hard cap.
    data = file.file.read(limit + 1)
    file.file.close()
    if len(data) > limit:
        raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB")
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File is empty")
    try:
        summary = import_statement(user.id, name, data, max_pdf_pages=settings.max_pdf_pages)
    except StatementImportError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        del data
    if summary.rows_inserted:
        autolearn.schedule(background, user.id, "upload")  # the import has already been saved
    return summary.to_dict()


@router.get("", response_model=list[ImportOut])
def list_imports(
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[ImportOut]:
    rows = session.scalars(
        select(ImportRecord).where(ImportRecord.user_id == user.id).order_by(desc(ImportRecord.created_at))
    ).all()
    return [ImportOut.of(r) for r in rows]
