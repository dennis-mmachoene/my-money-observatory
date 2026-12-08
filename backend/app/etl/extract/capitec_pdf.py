"""Extractor for Capitec PDF account statements (text PDFs, not scans).

The transaction table is read by word position, not by plain text, because
descriptions and categories wrap onto several lines and amounts use a space
as the thousands separator ("1 240.00").

Column boundaries are measured from the header row on every page
("Date Description Category Money In Money Out Fee* Balance"), so small
layout shifts between statement versions do not break parsing.

Unlike the CSV, a PDF row carries its fee inline (e.g. "-250.00 -8.00 1 062.41").
We split such rows into a principal row and a fee row, and give each the
balance it would have in the CSV export. This makes PDF and CSV rows for
the same transaction produce the same fingerprint.
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime

import pdfplumber

from app.etl.money import MoneyParseError, to_cents
from app.etl.types import ExtractResult, RawTransaction, SourceType, StatementMeta

log = logging.getLogger(__name__)

DATE_RE = re.compile(r"^\d{2}/\d{2}/\d{4}$")
AMOUNT_RE = re.compile(r"^-?\d{1,3}( \d{3})*\.\d{2}$")
ACCOUNT_RE = re.compile(r"\bAccount\s+(\d{6,16})\b")
FROM_RE = re.compile(r"From Date:\s*(\d{2}/\d{2}/\d{4})")
TO_RE = re.compile(r"To Date:\s*(\d{2}/\d{2}/\d{4})")
HOLDER_RE = re.compile(
    r"^(MR|MRS|MS|MISS|DR|PROF)\s+([A-Z][A-Z]+(?: [A-Z][A-Z]+)*?)(?:\s+Capitec Bank Limited)?$",
    re.M,
)
BALANCE_RE = re.compile(r"(Opening|Closing) Balance:\s*(-?R[\d \u00a0]+\.\d{2})")


class PdfFormatError(ValueError):
    pass


@dataclass
class _Columns:
    desc_x0: float
    cat_x0: float
    money_x0: float  # left edge of the "Money In" header: amounts live right of this
    in_x1: float
    out_x1: float
    fee_x1: float
    bal_x1: float


@dataclass
class _Row:
    posting_date: date
    desc: list[str] = field(default_factory=list)
    cat: list[str] = field(default_factory=list)
    money_in: str | None = None
    money_out: str | None = None
    fee: str | None = None
    balance: str | None = None
    page: int = 0


def looks_like_capitec_pdf(data: bytes) -> bool:
    if not data.startswith(b"%PDF-"):
        return False
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            first = pdf.pages[0].extract_text() or ""
    except Exception:  # noqa: BLE001 - any parser failure means "not ours"
        return False
    return "capitec" in first.lower()


def _find_header(words: list[dict]) -> tuple[_Columns, float] | None:
    by_top: dict[int, list[dict]] = {}
    for w in words:
        by_top.setdefault(round(w["top"]), []).append(w)
    for line in by_top.values():
        texts = [w["text"] for w in line]
        if "Description" in texts and "Category" in texts and "Balance" in texts and "Date" in texts:
            get = {w["text"]: w for w in line}
            moneys = sorted((w for w in line if w["text"] == "Money"), key=lambda w: w["x0"])
            fee = next((w for w in line if w["text"].startswith("Fee")), None)
            if len(moneys) != 2 or fee is None or "In" not in get or "Out" not in get:
                continue
            cols = _Columns(
                desc_x0=get["Description"]["x0"],
                cat_x0=get["Category"]["x0"],
                money_x0=moneys[0]["x0"],
                in_x1=get["In"]["x1"],
                out_x1=get["Out"]["x1"],
                fee_x1=fee["x1"],
                bal_x1=get["Balance"]["x1"],
            )
            return cols, max(w["bottom"] for w in line)
    return None


def _split_at(words: list[dict], boundary: float) -> list[dict]:
    """Split words that run across a column edge.

    A long description can touch the category column with no gap, so the PDF
    yields one word like '(Card 1234)Investments'. Using the character
    positions, we cut such a word into the part left of the edge and the part right of it.
    """
    out: list[dict] = []
    for w in words:
        chars = w.get("chars") or []
        if not chars or not (w["x0"] < boundary < w["x1"]):
            out.append(w)
            continue
        left = [c for c in chars if c["x0"] < boundary]
        right = [c for c in chars if c["x0"] >= boundary]
        if not left or not right:
            out.append(w)
            continue
        for part in (left, right):
            out.append(
                {
                    **w,
                    "text": "".join(c["text"] for c in part),
                    "x0": part[0]["x0"],
                    "x1": part[-1]["x1"],
                    "chars": part,
                }
            )
    return out


def _group_lines(words: list[dict], tolerance: float = 2.5) -> list[list[dict]]:
    lines: list[list[dict]] = []
    for w in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if lines and abs(lines[-1][0]["top"] - w["top"]) <= tolerance:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


def _merge_numbers(tokens: list[dict]) -> list[tuple[str, float]]:
    """Join tokens like '1' '000.00' into ('1 000.00', right_edge)."""
    merged: list[tuple[str, float, float]] = []  # text, x0, x1
    for t in tokens:
        if merged and t["x0"] - merged[-1][2] < 4.5:
            text, x0, _ = merged[-1]
            merged[-1] = (f"{text} {t['text']}", x0, t["x1"])
        else:
            merged.append((t["text"], t["x0"], t["x1"]))
    return [(text, x1) for text, _, x1 in merged]


def _assign_amount(row: _Row, text: str, x1: float, cols: _Columns) -> None:
    targets = {
        "money_in": cols.in_x1,
        "money_out": cols.out_x1,
        "fee": cols.fee_x1,
        "balance": cols.bal_x1,
    }
    name = min(targets, key=lambda k: abs(targets[k] - x1))
    setattr(row, name, text)


def _parse_rows(pdf: pdfplumber.PDF, warnings: list[str]) -> list[_Row]:
    rows: list[_Row] = []
    done = False
    for page_no, page in enumerate(pdf.pages, start=1):
        if done:
            break
        words = page.extract_words(keep_blank_chars=False, use_text_flow=False, return_chars=True)
        header = _find_header(words)
        if header is None:
            continue
        cols, header_bottom = header
        words = _split_at(words, cols.cat_x0 - 3)
        current: _Row | None = None
        for line in _group_lines([w for w in words if w["top"] > header_bottom]):
            text = " ".join(w["text"] for w in line)
            if text.startswith("* Includes VAT"):
                break
            if text.startswith("Pending Card Transactions"):
                done = True  # pending items are not posted transactions
                break
            if all(w["text"] == "*" for w in line):
                continue
            first = line[0]
            starts_row = first["x0"] < cols.desc_x0 - 2 and DATE_RE.match(first["text"])
            if starts_row:
                current = _Row(
                    posting_date=datetime.strptime(first["text"], "%d/%m/%Y").date(),
                    page=page_no,
                )
                rows.append(current)
                body = line[1:]
            elif current is not None:
                body = line
            else:
                continue
            amount_tokens = [w for w in body if w["x0"] >= cols.money_x0 - 6]
            for w in body:
                if w in amount_tokens:
                    continue
                (current.cat if w["x0"] >= cols.cat_x0 - 3 else current.desc).append(w["text"])
            for num_text, x1 in _merge_numbers(amount_tokens):
                # Newer statements mark VAT-bearing amounts with a trailing '*'.
                num_text = num_text.rstrip("*").strip()
                if not num_text:
                    continue
                if AMOUNT_RE.match(num_text):
                    _assign_amount(current, num_text, x1, cols)
                else:
                    warnings.append(f"Page {page_no}: unexpected text in amount area: {num_text!r}")
    return rows


def _meta_from_first_page(text: str) -> StatementMeta:
    def _d(m: re.Match | None) -> date | None:
        return datetime.strptime(m.group(1), "%d/%m/%Y").date() if m else None

    acct = ACCOUNT_RE.search(text)
    holder = HOLDER_RE.search(text)
    balances = {m.group(1): to_cents(m.group(2)) for m in BALANCE_RE.finditer(text)}
    return StatementMeta(
        bank="capitec",
        source_type=SourceType.PDF,
        account_number=acct.group(1) if acct else None,
        account_holder=f"{holder.group(1)} {holder.group(2)}".title() if holder else None,
        opening_balance_cents=balances.get("Opening"),
        closing_balance_cents=balances.get("Closing"),
        period_start=_d(FROM_RE.search(text)),
        period_end=_d(TO_RE.search(text)),
    )


DEFAULT_MAX_PAGES = 300


def extract_capitec_pdf(data: bytes, max_pages: int = DEFAULT_MAX_PAGES) -> ExtractResult:
    if not data.startswith(b"%PDF-"):
        raise PdfFormatError("Not a PDF file")
    warnings: list[str] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            # A page cap stops a hostile or broken file from tying up the server.
            if len(pdf.pages) > max_pages:
                raise PdfFormatError(
                    f"This PDF has {len(pdf.pages)} pages; the limit is {max_pages}. Upload a shorter statement period."
                )
            first_text = pdf.pages[0].extract_text() or ""
            if not first_text.strip():
                raise PdfFormatError(
                    "This PDF has no text layer (it is probably scanned). "
                    "OCR support is planned; please upload the CSV or a text PDF."
                )
            # Check page 1 before reading the rest, so a long PDF that is not a statement is refused at once.
            if "capitec" not in first_text.lower():
                raise PdfFormatError("This does not look like a Capitec statement. Upload a Capitec account statement.")
            meta = _meta_from_first_page(first_text)
            parsed = _parse_rows(pdf, warnings)
    except PdfFormatError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise PdfFormatError(f"Could not read PDF: {exc}") from exc

    if not parsed:
        raise PdfFormatError("No transaction table found. Is this a Capitec account statement?")

    out: list[RawTransaction] = []
    skipped = 0
    seq = 0
    for r in parsed:
        description = " ".join(r.desc).strip()
        category = " ".join(r.cat).strip() or None
        try:
            principal = (to_cents(r.money_in) or 0) + (to_cents(r.money_out) or 0)
            has_principal = r.money_in is not None or r.money_out is not None
            fee = to_cents(r.fee)
            balance = to_cents(r.balance)
        except MoneyParseError as exc:
            warnings.append(f"Page {r.page}: {exc}; row skipped")
            skipped += 1
            continue
        if not has_principal and fee is None:
            skipped += 1  # e.g. "Acc Status Enq", failed debit order notices
            continue
        if balance is None:
            warnings.append(f"Page {r.page}: row without balance skipped: {description[:60]}")
            skipped += 1
            continue
        if has_principal:
            seq += 1
            out.append(
                RawTransaction(
                    source_row=seq,
                    posting_date=r.posting_date,
                    description=description,
                    amount_cents=principal,
                    # The printed balance is after principal AND fee.
                    balance_cents=balance - (fee or 0),
                    bank_category=category,
                    is_fee=category == "Fees",
                )
            )
        if fee is not None:
            seq += 1
            out.append(
                RawTransaction(
                    source_row=seq,
                    posting_date=r.posting_date,
                    description=description if not has_principal else f"Fee: {description}",
                    amount_cents=fee,
                    balance_cents=balance,
                    bank_category="Fees",
                    bank_parent_category="Fees",
                    is_fee=True,
                )
            )

    if meta.period_start is None and out:
        meta.period_start = out[0].posting_date
    if meta.period_end is None and out:
        meta.period_end = out[-1].posting_date
    log.info("Capitec PDF: %d rows extracted, %d skipped", len(out), skipped)
    return ExtractResult(meta=meta, rows=out, skipped_rows=skipped, warnings=warnings)
