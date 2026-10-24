#!/usr/bin/env python3
"""Aggregate points engagement stats (admin/script only).

No per-user dumps — prints cohort / distribution summaries only.
"""

from __future__ import annotations

import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# Allow running as `python tools/points_stats.py` from repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlmodel import Session, select

from database import engine
from models import PointsBalance, PointsLedger, User


def _median(values: list[float]) -> float:
    if not values:
        return 0.0
    return float(statistics.median(values))


def main() -> None:
    with Session(engine) as session:
        opens = session.exec(
            select(PointsLedger).where(PointsLedger.event_type == "app_open")
        ).all()
        dau: dict[str, set[int]] = defaultdict(set)
        for row in opens:
            dau[row.day_key.isoformat()].add(row.user_id)

        print("=== DAU (distinct app_open) ===")
        for day in sorted(dau.keys())[-30:]:
            print(f"  {day}: {len(dau[day])}")

        # D1 / D7 retention by signup-day cohort (User has no created_at —
        # approximate cohort from first ledger event day).
        first_day: dict[int, date] = {}
        all_ledger = session.exec(select(PointsLedger)).all()
        for row in all_ledger:
            prev = first_day.get(row.user_id)
            if prev is None or row.day_key < prev:
                first_day[row.user_id] = row.day_key

        active_days: dict[int, set[date]] = defaultdict(set)
        for row in all_ledger:
            active_days[row.user_id].add(row.day_key)

        cohorts: dict[str, list[int]] = defaultdict(list)
        for uid, d0 in first_day.items():
            cohorts[d0.isoformat()].append(uid)

        print("=== Retention (by first ledger day cohort) ===")
        for cohort_day in sorted(cohorts.keys())[-14:]:
            uids = cohorts[cohort_day]
            d0 = date.fromisoformat(cohort_day)
            d1 = d0 + timedelta(days=1)
            d7 = d0 + timedelta(days=7)
            n = len(uids)
            r1 = sum(1 for u in uids if d1 in active_days[u]) / n if n else 0
            r7 = sum(1 for u in uids if d7 in active_days[u]) / n if n else 0
            print(f"  {cohort_day}: n={n} D1={r1:.0%} D7={r7:.0%}")

        balances = session.exec(select(PointsBalance)).all()
        streaks = [int(b.streak_current or 0) for b in balances]
        print("=== Streaks ===")
        print(f"  users_with_balance={len(streaks)}")
        print(f"  avg_current={statistics.mean(streaks) if streaks else 0:.2f}")
        print(f"  median_current={_median([float(s) for s in streaks]):.1f}")
        buckets = Counter()
        for s in streaks:
            if s <= 0:
                buckets["0"] += 1
            elif s < 3:
                buckets["1-2"] += 1
            elif s < 7:
                buckets["3-6"] += 1
            elif s < 14:
                buckets["7-13"] += 1
            elif s < 30:
                buckets["14-29"] += 1
            else:
                buckets["30+"] += 1
        for k in ("0", "1-2", "3-6", "7-13", "14-29", "30+"):
            print(f"  bucket {k}: {buckets[k]}")

        mix = Counter(r.event_type for r in all_ledger)
        print("=== Event mix ===")
        for et, n in mix.most_common():
            print(f"  {et}: {n}")

        issued: dict[str, int] = defaultdict(int)
        for row in all_ledger:
            if int(row.points or 0) > 0:
                issued[row.day_key.isoformat()] += int(row.points)
        print("=== Points issued per day (last 30) ===")
        for day in sorted(issued.keys())[-30:]:
            print(f"  {day}: {issued[day]}")

        # Near caps: earned daily near 60 or monthly near 1500
        from lib.services.points_service import DAILY_CAP, MONTHLY_CAP

        near_daily = 0
        near_monthly = 0
        by_user_day: dict[tuple[int, date], int] = defaultdict(int)
        by_user_month: dict[tuple[int, str], int] = defaultdict(int)
        for row in all_ledger:
            if int(row.points or 0) <= 0:
                continue
            by_user_day[(row.user_id, row.day_key)] += int(row.points)
            by_user_month[(row.user_id, row.day_key.strftime("%Y-%m"))] += int(
                row.points
            )
        near_daily = sum(1 for v in by_user_day.values() if v >= DAILY_CAP - 10)
        near_monthly = sum(
            1 for v in by_user_month.values() if v >= MONTHLY_CAP - 100
        )
        print("=== Near caps ===")
        print(f"  user-days within 10 of daily cap: {near_daily}")
        print(f"  user-months within 100 of monthly cap: {near_monthly}")
        print(f"  total_users={len(session.exec(select(User)).all())}")


if __name__ == "__main__":
    main()
