"""Import one or more statement files from the command line.

Usage:
    python -m scripts.import_statements path/to/*.csv path/to/*.pdf --user YOUR_USER_ID

YOUR_USER_ID is your Supabase user id (Authentication > Users in the Supabase dashboard),
so the transactions belong to you when you sign in to the app. Without --user they go to
the local dev user, which only local mode (no sign-in) can see.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from app.config import get_settings
from app.etl.money import format_rands  # noqa: F401  (handy in interactive use)
from app.etl.service import StatementImportError, import_statement


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--user", default=get_settings().dev_user_id)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)

    # PowerShell passes "*.csv" through unexpanded, so expand patterns here as well.
    files: list[Path] = []
    for f in args.files:
        matches = sorted(f.parent.glob(f.name)) if any(c in f.name for c in "*?[") else [f]
        files.extend(matches)
    if not files:
        print("No statement files matched.")
        return 1

    # Oldest statements first gives the most natural history, but order does not change the result.
    failed = 0
    for path in sorted(files):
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
