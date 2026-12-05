"""One entry point for importing a statement file: detect, extract, validate,
transform and load. Used by both the API and the command line script."""

from __future__ import annotations

import logging
from pathlib import PurePath

from sqlalchemy.exc import IntegrityError

from app.db import session_scope
from app.etl.extract.capitec_csv import CsvFormatError, extract_capitec_csv, looks_like_capitec_csv
from app.etl.extract.capitec_pdf import PdfFormatError, extract_capitec_pdf
from app.etl.load import ImportSummary, load_statement, record_failed_import
from app.etl.transform.pipeline import TransformError, transform
from app.etl.transform.validate import validate_extract
from app.etl.types import ExtractResult

log = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".csv", ".pdf"}


class StatementImportError(ValueError):
    """A file that cannot be imported. The message is safe to show the user."""


def detect_and_extract(filename: str, data: bytes) -> ExtractResult:
    ext = PurePath(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise StatementImportError(f"Unsupported file type '{ext}'. Upload a Capitec CSV or PDF statement.")
    try:
        if ext == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise StatementImportError("The file is named .pdf but is not a PDF.")
            return extract_capitec_pdf(data)
        text = data[:4096].decode("utf-8-sig", errors="replace")
        if not looks_like_capitec_csv(text):
            raise StatementImportError("This CSV does not look like a Capitec statement export.")
        return extract_capitec_csv(data)
    except (CsvFormatError, PdfFormatError) as exc:
        raise StatementImportError(str(exc)) from exc


def import_statement(user_id: str, filename: str, data: bytes) -> ImportSummary:
    """Import one file. Raises StatementImportError for user-facing problems."""
    safe_name = PurePath(filename).name
    try:
        extract = detect_and_extract(safe_name, data)
        warnings = validate_extract(extract)
        clean = transform(extract)
    except (StatementImportError, TransformError) as exc:
        with session_scope() as s:
            record_failed_import(
                s,
                user_id=user_id,
                filename=safe_name,
                file_bytes=data,
                source_type=PurePath(safe_name).suffix.lstrip(".") or "unknown",
                error=str(exc),
            )
        raise StatementImportError(str(exc)) from exc

    for attempt in (1, 2):
        try:
            with session_scope() as s:
                return load_statement(
                    s,
                    user_id=user_id,
                    filename=safe_name,
                    file_bytes=data,
                    extract=extract,
                    clean=clean,
                    warnings=warnings,
                )
        except IntegrityError:
            # Another import for the same user committed overlapping rows at the
            # same moment. Retry once; the second pass sees them as duplicates.
            log.warning("Integrity conflict importing %s (attempt %d)", safe_name, attempt)
            if attempt == 2:
                raise
    raise RuntimeError("unreachable")
