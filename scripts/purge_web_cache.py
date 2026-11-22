#!/usr/bin/env python3
"""Purge historical ScanHistory rows that stored web/grounded ingredient lists.

SCAN-1 Decision 2: owners run this later if they want to clear pre-decision
rows that still hold web-derived ``ingredients_text``.

Default is dry-run. Never run with --apply from an agent session unless Omar
explicitly asks. Does not touch Railway production from this script alone —
it uses the same DATABASE_URL / env the operator points it at.

Usage:
  python scripts/purge_web_cache.py
  python scripts/purge_web_cache.py --apply
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually clear ingredients_text on web_search rows (default: dry-run).",
    )
    args = parser.parse_args()

    # Prefer public URL only if the operator set it; never print it.
    _ = os.environ.get("DATABASE_PUBLIC_URL") or os.environ.get("DATABASE_URL")

    from sqlmodel import Session, select

    from database import engine
    from models import ScanHistory

    cleared = 0
    matched = 0
    with Session(engine) as session:
        rows = list(
            session.exec(
                select(ScanHistory).where(
                    ScanHistory.ingredients_source == "web_search"
                )
            ).all()
        )
        matched = len(rows)
        for row in rows:
            if not (row.ingredients_text or "").strip():
                continue
            cleared += 1
            if args.apply:
                row.ingredients_text = ""
                # Break any hash that could still collide with a photo list.
                row.ingredients_hash = f"web-purged:{row.scan_id}"
        if args.apply:
            session.commit()

    mode = "APPLY" if args.apply else "DRY_RUN"
    print(f"purge_web_cache mode={mode} matched_web_rows={matched} would_clear_or_cleared={cleared}")
    if not args.apply:
        print("Re-run with --apply to clear ingredients_text on those rows.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
