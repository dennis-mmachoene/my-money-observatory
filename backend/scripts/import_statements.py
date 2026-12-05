"""Import one or more statement files from the command line.

Usage:
    python -m scripts.import_statements path/to/*.csv path/to/*.pdf [--user USER_ID]
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from app.config import get_settings
from app.db import init_db
from app.etl.money import format_rands  # noqa: F401  (handy in interactive use)
from app.etl.service import StatementImportError, import_statement


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--user", default=get_settings().dev_user_id)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    init_db()

    # Oldest statements first gives the most natural history, but order does not change the result.
    failed = 0
    for path in sorted(args.files):
        try:
            s = import_statement(args.user, path.name, path.read_bytes())
        except StatementImportError as exc:
            failed += 1
            print(f"FAILED  {path.name}: {exc}")
            continue
        print(
            f"{path.name}\n  period {s.period_start} to {s.period_end} | extracted {s.rows_extracted} | "
            f"new {s.rows_inserted} | duplicates {s.rows_duplicate} | enriched {s.rows_enriched} | "
            f"skipped {s.rows_skipped} | possible duplicates {s.rows_possible_duplicate}"
        )
        for w in s.warnings:
            print(f"  ! {w}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
