"""One-time move of the old backend/local_rules.json into your rules in the database.

    python -m scripts.import_local_rules --user YOUR_USER_ID [--file path/to/local_rules.json]

Each entry {"pattern": ..., "category": ...} becomes one of your rules (shown under "Your data"
in the app), is applied to all your transactions, and from then on to every import. Running it
twice changes nothing. Afterwards the file is no longer used: delete it.

YOUR_USER_ID is your Supabase user id (Authentication > Users in the Supabase dashboard).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from sqlalchemy import select

from app.analytics import rules as R
from app.analytics.categories import CATEGORIES
from app.db import DatabaseConfigError, session_scope
from app.models import AuditLog, UserRule

DEFAULT_FILE = Path(__file__).resolve().parent.parent / "local_rules.json"
MAX_PATTERN = 200


def read_entries(path: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """Valid (pattern, category) pairs, and a list of problems with the rest. Never prints patterns."""
    data = json.loads(path.read_text(encoding="utf-8"))
    good, problems = [], []
    for i, entry in enumerate(data if isinstance(data, list) else []):
        try:
            pattern, category = str(entry["pattern"]), str(entry["category"])
            if category not in CATEGORIES:
                raise ValueError("unknown category")
            if not pattern or len(pattern) > MAX_PATTERN:
                raise ValueError(f"pattern must be 1 to {MAX_PATTERN} characters")
            re.compile(pattern, re.I)
            good.append((pattern.lower(), category))
        except (KeyError, TypeError, ValueError, re.error) as exc:
            problems.append(f"entry {i + 1}: {exc}")
    return good, problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Move local_rules.json into your rules")
    parser.add_argument("--user", required=True, help="your Supabase user id")
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE)
    args = parser.parse_args(argv)
    if not args.file.is_file():
        print(f"No rules file at {args.file}. Nothing to do.")
        return 0
    try:
        entries, problems = read_entries(args.file)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Could not read {args.file}: {exc}", file=sys.stderr)
        return 1
    for p in problems:
        print(f"Skipped {p}")
    try:
        with session_scope() as s:
            added = 0
            for pattern, category in entries:
                exists = s.scalar(
                    select(UserRule).where(
                        UserRule.user_id == args.user,
                        UserRule.match_type == "regex",
                        UserRule.pattern == pattern,
                        UserRule.direction == "any",
                    )
                )
                if exists:
                    continue
                s.add(
                    UserRule(
                        user_id=args.user,
                        action="category",
                        category=category,
                        match_type="regex",
                        pattern=pattern,
                        direction="any",
                        label=pattern,  # shown only to you, in your own app
                        source="imported",
                    )
                )
                added += 1
            s.flush()
            changed = R.apply_rules(s, args.user)
            s.add(
                AuditLog(
                    user_id=args.user,
                    entity="rule",
                    entity_id="import",
                    action="import",
                    before=None,
                    after={"rules_added": added, "changed_transactions": changed},
                )
            )
    except DatabaseConfigError as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 1
    print(f"Added {added} rule(s) ({len(entries) - added} already there); {changed} transaction(s) updated.")
    if added or entries:
        print(f"Your rules now live in the database. You can delete {args.file.name}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
