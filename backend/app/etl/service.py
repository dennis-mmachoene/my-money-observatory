"""One entry point for importing a statement file: detect, extract, validate,
transform and load. Used by both the API and the command line script."""

from __future__ import annotations

import logging
import re
from pathlib import PurePath

from sqlalchemy.exc import IntegrityError

from app.analytics.rules import apply_rules
from app.db import session_scope
from app.etl.extract.capitec_csv import CsvFormatError, extract_capitec_csv, looks_like_capitec_csv
from app.etl.extract.capitec_pdf import DEFAULT_MAX_PAGES, PdfFormatError, extract_capitec_pdf
from app.etl.load import ImportSummary, load_statement, record_failed_import
from app.etl.transform.pipeline import TransformError, transform
from app.etl.transform.validate import validate_extract
from app.etl.types import ExtractResult

log = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".csv", ".pdf"}


_UNSAFE_NAME = re.compile(r"[\x00-\x1f\x7f<>:\"|?*]")


def safe_filename(name: str) -> str:
    """Keep only the file's own name: no folders (/ or \\), control or reserved characters, at most 200 chars."""
    base = re.split(r"[/\\]", name or "")[-1]
    base = _UNSAFE_NAME.sub("_", base).strip(" .") or "statement"
    if len(base) > 200:
        stem, dot, ext = base.rpartition(".")
        base = (stem[: 200 - len(ext) - 1] + dot + ext) if dot and len(ext) <= 5 else base[:200]
    return base


class StatementImportError(ValueError):
    """A file that cannot be imported. The message is safe to show the user."""


def detect_and_extract(filename: str, data: bytes, max_pdf_pages: int = DEFAULT_MAX_PAGES) -> ExtractResult:
    ext = PurePath(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise StatementImportError(f"Unsupported file type '{ext}'. Upload a Capitec CSV or PDF statement.")
    try:
        if ext == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise StatementImportError("The file is named .pdf but is not a PDF.")
            return extract_capitec_pdf(data, max_pages=max_pdf_pages)
        text = data[:4096].decode("utf-8-sig", errors="replace")
        if not looks_like_capitec_csv(text):
            raise StatementImportError("This CSV does not look like a Capitec statement export.")
        return extract_capitec_csv(data)
    except (CsvFormatError, PdfFormatError) as exc:
        raise StatementImportError(str(exc)) from exc


def import_statement(user_id: str, filename: str, data: bytes, max_pdf_pages: int = DEFAULT_MAX_PAGES) -> ImportSummary:
    """Import one file. Raises StatementImportError for user-facing problems."""
    safe_name = safe_filename(filename)
    try:
        extract = detect_and_extract(safe_name, data, max_pdf_pages)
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
                summary = load_statement(
                    s,
                    user_id=user_id,
                    filename=safe_name,
                    file_bytes=data,
                    extract=extract,
                    clean=clean,
                    warnings=warnings,
                )
                s.flush()
                apply_rules(s, user_id)  # the user's own rules apply to new rows straight away
                return summary
        except IntegrityError:
            # Another import for the same user committed overlapping rows at the
            # same moment. Retry once; the second pass sees them as duplicates.
            log.warning("Integrity conflict importing %s (attempt %d)", safe_name, attempt)
            if attempt == 2:
                raise
    raise RuntimeError("unreachable")
