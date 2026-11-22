#!/usr/bin/env python3
"""Aggregate scan_events cost metrics (SCAN-1 Part 6). No secrets in output."""

from __future__ import annotations

import argparse
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()

    from sqlmodel import Session, select

    from database import engine
    from models import ScanEvent

    cutoff = datetime.utcnow() - timedelta(days=max(1, args.days))
    with Session(engine) as session:
        rows = list(
            session.exec(select(ScanEvent).where(ScanEvent.created_at >= cutoff)).all()
        )

    n = len(rows) or 1
    by_layer = Counter(r.layer for r in rows)
    by_basis = Counter(r.ingredient_basis for r in rows)
    by_outcome = Counter(r.outcome for r in rows)
    total_cost = sum(float(r.est_cost_usd or 0) for r in rows)
    lat = [int(r.latency_ms or 0) for r in rows]
    lat_sorted = sorted(lat)

    def pct(p: float) -> int:
        if not lat_sorted:
            return 0
        idx = min(len(lat_sorted) - 1, int(round((p / 100.0) * (len(lat_sorted) - 1))))
        return lat_sorted[idx]

    print(f"scan_cost_report days={args.days} events={len(rows)}")
    print(f"cost_per_1000_usd={round((total_cost / n) * 1000, 4)}")
    print(f"catalog_hit_rate={by_layer.get('catalog', 0) / n:.3f}")
    print(f"obf_hit_rate={by_layer.get('obf', 0) / n:.3f}")
    print(f"basis_full={by_basis.get('full', 0) / n:.3f}")
    print(f"basis_partial={by_basis.get('partial', 0) / n:.3f}")
    print(f"basis_none={by_basis.get('none', 0) / n:.3f}")
    print(f"verdict_rate={by_outcome.get('verdict', 0) / n:.3f}")
    print(
        f"needs_single_product_rate={by_outcome.get('needs_single_product', 0) / n:.3f}"
    )
    print(f"latency_p50_ms={pct(50)} latency_p95_ms={pct(95)}")
    print(f"layers={dict(by_layer)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
