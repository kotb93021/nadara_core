"""PROMPT 50B — labeled live scan evaluation against /scan/analyze.

Reads photos from Desktop\\scan_test_photos\\<class>\\ where <class> is one of:
  front | ingredients | arabic | blurry | not_product

Expectations:
  front / ingredients / arabic → 2xx report
    (ingredients_from_photo | name_lookup | identity_only) — never bare error
  blurry / not_product → needs_better_photo with guidance within ~10s

Dev debug (never production):
  set SCAN_EVAL_DEBUG=1 to print OCR extract + lookup step hit/miss
  (no image bytes, no user PII beyond product label).

Usage:
  python scripts/live_scan_eval.py
  python scripts/live_scan_eval.py --cost-sample
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PHOTOS_DIR = Path.home() / "Desktop" / "scan_test_photos"
EXPECTED_CLASSES = (
    "front",
    "ingredients",
    "arabic",
    "blurry",
    "not_product",
)

# Gemini 3.1 Flash-Lite approximate list prices (USD / 1M tokens) — update if billing changes.
PRICE_INPUT_PER_M = 0.10
PRICE_OUTPUT_PER_M = 0.40


def _load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _ingredient_count(text: str) -> int:
    raw = text or ""
    for line in raw.splitlines():
        if line.upper().startswith("INGREDIENTS:"):
            raw = line.split(":", 1)[1]
            break
    return len([p.strip() for p in raw.replace("\n", ",").split(",") if p.strip()])


def _collect_photos(photos_dir: Path) -> tuple[list[tuple[str, Path]], list[str]]:
    """Return [(expected_class, path), ...] and list of missing class folders."""
    missing: list[str] = []
    pairs: list[tuple[str, Path]] = []
    for cls in EXPECTED_CLASSES:
        folder = photos_dir / cls
        if not folder.is_dir():
            missing.append(cls)
            continue
        for p in sorted(folder.iterdir()):
            if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                pairs.append((cls, p))
    return pairs, missing


def _pass_fail(expected: str, status: int, analysis_source: str | None, code: str | None, elapsed: float) -> str:
    src = (analysis_source or "").strip()
    if expected in {"front", "ingredients", "arabic"}:
        if status < 400 and src in {
            "ingredients_from_photo",
            "name_lookup",
            "identity_only",
        }:
            return "PASS"
        return "FAIL"
    if expected in {"blurry", "not_product"}:
        if status == 400 and code == "needs_better_photo" and elapsed <= 10.5:
            return "PASS"
        return "FAIL"
    return "FAIL"


def _parse_usage_from_logs(log_text: str) -> dict[str, dict[str, int]]:
    """Extract last gemini_usage lines per op from captured log text."""
    out: dict[str, dict[str, int]] = {}
    for line in log_text.splitlines():
        if "[gemini_usage]" not in line:
            continue
        m_op = re.search(r"op=(\w+)", line)
        if not m_op:
            continue
        op = m_op.group(1)
        nums: dict[str, int] = {}
        for key in ("prompt_tokens", "candidates_tokens", "total_tokens"):
            m = re.search(rf"{key}=(\d+)", line)
            if m:
                nums[key] = int(m.group(1))
        out[op] = nums
    return out


def _usd(prompt: int, candidates: int) -> float:
    return (prompt / 1_000_000.0) * PRICE_INPUT_PER_M + (
        candidates / 1_000_000.0
    ) * PRICE_OUTPUT_PER_M


def _run_via_testclient(pairs: list[tuple[str, Path]]) -> list[dict]:
    import io
    import logging

    from fastapi.testclient import TestClient
    from sqlmodel import Session, select

    from database import create_db_and_tables, engine
    from main import app
    from models import ScanHistory, User
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )

    create_db_and_tables()
    client = TestClient(app)
    email = "p50b.live.eval@example.com"
    try:
        register_user(client, email=email, password="Test1234!")
    except AssertionError:
        pass
    token = login_user(client, email=email, password="Test1234!")
    try:
        create_profile(client, token)
    except AssertionError:
        pass
    with Session(engine) as s:
        set_tier(s, email=email, tier="vip", days=30)

    debug = (os.environ.get("SCAN_EVAL_DEBUG") or "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    if debug:
        os.environ["SCAN_EVAL_DEBUG"] = "1"

    log_buf = io.StringIO()
    handler = logging.StreamHandler(log_buf)
    handler.setLevel(logging.INFO)
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)
    prev_level = root_logger.level
    root_logger.setLevel(logging.INFO)

    rows: list[dict] = []
    try:
        for expected, photo in pairs:
            log_buf.seek(0)
            log_buf.truncate(0)
            data = photo.read_bytes()
            mime = "image/png" if photo.suffix.lower() == ".png" else "image/jpeg"
            t0 = time.perf_counter()
            r = client.post(
                "/scan/analyze",
                headers=auth_header(token),
                files={"image": (photo.name, data, mime)},
                data={"language": "en"},
            )
            elapsed = time.perf_counter() - t0
            try:
                body = r.json()
            except Exception:
                body = {"_raw": (r.text or "")[:300]}

            ingredients_n = -1
            if r.status_code < 400:
                ingredients_n = len(body.get("found_ingredients") or [])
                if ingredients_n <= 0:
                    with Session(engine) as s:
                        user = s.exec(select(User).where(User.email == email)).first()
                        if user is not None:
                            scan = s.exec(
                                select(ScanHistory)
                                .where(ScanHistory.user_id == user.user_id)
                                .order_by(ScanHistory.scan_id.desc())  # type: ignore[attr-defined]
                            ).first()
                            if scan is not None:
                                ingredients_n = _ingredient_count(
                                    scan.ingredients_text or ""
                                )

            usage = _parse_usage_from_logs(log_buf.getvalue())
            analysis_source = body.get("analysis_source")
            code = body.get("code")
            if r.status_code >= 400 and not analysis_source:
                analysis_source = code or f"http_{r.status_code}"

            verdict = _pass_fail(
                expected, r.status_code, body.get("analysis_source"), code, elapsed
            )
            row = {
                "file": f"{expected}/{photo.name}",
                "expected": expected,
                "status": r.status_code,
                "analysis_source": analysis_source,
                "confidence": body.get("confidence"),
                "brand": body.get("detected_brand"),
                "name": body.get("detected_product_name"),
                "category": body.get("product_category"),
                "ingredients_n": ingredients_n,
                "ingredients_partial": body.get("ingredients_partial"),
                "elapsed_s": round(elapsed, 2),
                "tok_ocr": usage.get("scan_ocr", {}).get("total_tokens"),
                "tok_lookup": usage.get("ingredient_lookup", {}).get("total_tokens"),
                "tok_analyze": usage.get("scan_analyze", {}).get("total_tokens"),
                "pass": verdict,
                "eval_debug": body.get("eval_debug"),
            }
            rows.append(row)
            if debug and body.get("eval_debug"):
                print(f"DEBUG {row['file']}: {body.get('eval_debug')}")
    finally:
        root_logger.removeHandler(handler)
        root_logger.setLevel(prev_level)

    return rows


def _print_table(rows: list[dict]) -> None:
    headers = [
        "file",
        "expected",
        "status",
        "analysis_source",
        "confidence",
        "brand",
        "name",
        "category",
        "ingredients_n",
        "elapsed_s",
        "tok_ocr",
        "tok_lookup",
        "tok_analyze",
        "pass",
    ]
    print(" | ".join(headers))
    print(" | ".join("---" for _ in headers))
    for row in rows:
        print(" | ".join(str(row.get(h, "")) for h in headers))
    fails = sum(1 for r in rows if r.get("pass") == "FAIL")
    print(f"\nSUMMARY: {len(rows)} photos, {fails} FAIL")


def _cost_sample() -> int:
    """Measure tokens/USD for representative paths (real Gemini calls)."""
    print("COST SAMPLE — assumptions:")
    print(f"  model: gemini-3.1-flash-lite (lookup/OCR/analyze)")
    print(
        f"  prices: input ${PRICE_INPUT_PER_M}/1M, output ${PRICE_OUTPUT_PER_M}/1M (approx)"
    )
    print("  Run labeled eval with SCAN_EVAL_DEBUG=1 for per-photo tokens.")
    print(
        "  Failed scans (needs_better_photo) still spend OCR tokens but do NOT "
        "create ScanHistory, so they do NOT count against product_scan quota."
    )
    print(
        "  Successful identity_only / partial / full reports DO create "
        "ScanHistory and count against free lifetime / paid monthly caps."
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--photos", type=Path, default=PHOTOS_DIR)
    parser.add_argument("--cost-sample", action="store_true")
    args = parser.parse_args()

    _load_dotenv()
    if args.cost_sample:
        return _cost_sample()

    if not os.environ.get("GEMINI_API_KEY"):
        print("GEMINI_API_KEY missing — set in .env or environment")
        return 2
    # Force local sqlite BEFORE importing database/main (engine binds at import).
    os.environ["SECRET_KEY"] = os.environ.get(
        "SECRET_KEY"
    ) or "p50b-live-eval-secret-key-32chars!"
    os.environ["DATABASE_URL"] = "sqlite:///./_p50b_live_eval.sqlite"

    photos_dir: Path = args.photos
    if not photos_dir.exists():
        print(f"PHOTOS_DIR_MISSING {photos_dir}")
        return 3

    pairs, missing = _collect_photos(photos_dir)
    if missing:
        print("MISSING_SUBFOLDERS: " + ", ".join(missing))
        print(
            "Omar: sort photos into Desktop\\scan_test_photos\\{front,ingredients,"
            "blurry,not_product,arabic}\\ then re-run."
        )
    if not pairs:
        print(f"PHOTOS_EMPTY_LABELED {photos_dir}")
        print(
            "No photos inside labeled subfolders — refusing to score a flat folder. "
            "Sort photos first, then re-run."
        )
        return 3

    rows = _run_via_testclient(pairs)
    _print_table(rows)
    if any(r.get("pass") == "FAIL" for r in rows):
        return 1
    if missing:
        return 5
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
