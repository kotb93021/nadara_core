#!/usr/bin/env python3
"""Reconcile points_balance.spendable_balance vs SUM(points_ledger.points).

Prints only mismatch counts and user ids — no full dumps.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func
from sqlmodel import Session, select

from database import engine
from models import PointsBalance, PointsLedger


def main() -> None:
    mismatches: list[tuple[int, int, int]] = []
    with Session(engine) as session:
        balances = session.exec(select(PointsBalance)).all()
        for bal in balances:
            uid = int(bal.user_id)
            total = session.exec(
                select(func.coalesce(func.sum(PointsLedger.points), 0)).where(
                    PointsLedger.user_id == uid
                )
            ).one()
            total_i = int(total or 0)
            spendable = int(bal.spendable_balance or 0)
            if spendable != total_i:
                mismatches.append((uid, spendable, total_i))

        # Ledger users with no balance row
        ledger_users = {
            int(r)
            for r in session.exec(select(PointsLedger.user_id).distinct()).all()
        }
        balance_users = {int(b.user_id) for b in balances}
        orphan_ledger = sorted(ledger_users - balance_users)

    print(f"checked_balances={len(balances)}")
    print(f"mismatch_count={len(mismatches)}")
    for uid, spendable, total in mismatches:
        print(f"  user_id={uid} spendable={spendable} ledger_sum={total}")
    print(f"orphan_ledger_users={len(orphan_ledger)}")
    for uid in orphan_ledger[:50]:
        print(f"  user_id={uid}")


if __name__ == "__main__":
    main()
