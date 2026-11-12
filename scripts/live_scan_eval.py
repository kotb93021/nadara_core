"""PROMPT 50 — live scan evaluation against local /scan/analyze.

Reads photos from Desktop\\scan_test_photos\\ (never commit them).
Uses local .env GEMINI_API_KEY. Prints: HTTP status, analysis_source,
confidence, ingredient count, brand/name, elapsed seconds, tokens if logged.

Usage (PowerShell):
  cd C:\\Users\\omar\\Desktop\\nadara_core
  # start API separately, or this script can use TestClient with real Gemini:
  python scripts/live_scan_eval.py
  python scripts/live_scan_eval.py --base http://127.0.0.1:8000 --token <jwt>
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PHOTOS_DIR = Path.home() / "Desktop" / "scan_test_photos"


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
    # Prefer the INGREDIENTS: line when present.
    for line in raw.splitlines():
        if line.upper().startswith("INGREDIENTS:"):
            raw = line.split(":", 1)[1]
            break
    parts = [p.strip() for p in raw.replace("\n", ",").split(",") if p.strip()]
    return len(parts)


def _run_via_testclient(photos: list[Path]) -> list[dict]:
    from fastapi.testclient import TestClient

    from database import create_db_and_tables
    from main import app
    from sqlmodel import Session, select

    from database import engine
    from models import User
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )

    create_db_and_tables()
    client = TestClient(app)
    email = "p50.live.eval@example.com"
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

    rows: list[dict] = []
    for photo in photos:
        data = photo.read_bytes()
        mime = "image/jpeg"
        if photo.suffix.lower() in {".png"}:
            mime = "image/png"
        t0 = time.perf_counter()
        r = client.post(
            "/scan/analyze",
            headers=auth_header(token),
            files={"image": (photo.name, data, mime)},
            data={"language": "en"},
        )
        elapsed = time.perf_counter() - t0
        body: dict = {}
        try:
            body = r.json()
        except Exception:
            body = {"_raw": r.text[:300]}
        ingredients_n = -1
        if r.status_code < 400:
            from sqlmodel import Session, select

            from database import engine
            from models import ScanHistory, User

            with Session(engine) as s:
                user = s.exec(select(User).where(User.email == email)).first()
                if user is not None:
                    scan = s.exec(
                        select(ScanHistory)
                        .where(ScanHistory.user_id == user.user_id)
                        .order_by(ScanHistory.scan_id.desc())  # type: ignore[attr-defined]
                    ).first()
                    if scan is not None:
                        ingredients_n = _ingredient_count(scan.ingredients_text or "")
        rows.append(
            {
                "file": photo.name,
                "status": r.status_code,
                "code": body.get("code"),
                "analysis_source": body.get("analysis_source"),
                "confidence": body.get("confidence"),
                "brand": body.get("detected_brand"),
                "name": body.get("detected_product_name"),
                "category": body.get("product_category"),
                "ingredients_n": ingredients_n,
                "has_guidance": bool(body.get("guidance")),
                "elapsed_s": round(elapsed, 2),
                "lookup_notice": (body.get("lookup_notice") or "")[:80],
            }
        )
    return rows


def _run_via_http(base: str, token: str, photos: list[Path]) -> list[dict]:
    import httpx

    rows: list[dict] = []
    for photo in photos:
        data = photo.read_bytes()
        mime = "image/jpeg" if photo.suffix.lower() != ".png" else "image/png"
        t0 = time.perf_counter()
        r = httpx.post(
            f"{base.rstrip('/')}/scan/analyze",
            headers={"Authorization": f"Bearer {token}"},
            files={"image": (photo.name, data, mime)},
            data={"language": "en"},
            timeout=120.0,
        )
        elapsed = time.perf_counter() - t0
        try:
            body = r.json()
        except Exception:
            body = {"_raw": r.text[:300]}
        rows.append(
            {
                "file": photo.name,
                "status": r.status_code,
                "code": body.get("code"),
                "analysis_source": body.get("analysis_source"),
                "confidence": body.get("confidence"),
                "brand": body.get("detected_brand"),
                "name": body.get("detected_product_name"),
                "category": body.get("product_category"),
                "ingredients_n": -1,
                "has_guidance": bool(body.get("guidance")),
                "elapsed_s": round(elapsed, 2),
                "lookup_notice": (body.get("lookup_notice") or "")[:80],
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--photos", type=Path, default=PHOTOS_DIR)
    parser.add_argument("--base", default="")
    parser.add_argument("--token", default="")
    args = parser.parse_args()

    _load_dotenv()
    if not os.environ.get("GEMINI_API_KEY"):
        print("GEMINI_API_KEY missing — set in .env or environment")
        return 2
    os.environ.setdefault("SECRET_KEY", "p50-live-eval-secret-key-32chars!!")
    os.environ.setdefault("DATABASE_URL", "sqlite:///./_p50_live_eval.sqlite")

    photos_dir: Path = args.photos
    if not photos_dir.exists():
        print(f"PHOTOS_DIR_MISSING {photos_dir}")
        print("Omar: put test photos here, then re-run.")
        return 3
    photos = sorted(
        [
            p
            for p in photos_dir.iterdir()
            if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
        ]
    )
    if not photos:
        print(f"PHOTOS_EMPTY {photos_dir}")
        return 3

    if args.base and args.token:
        rows = _run_via_http(args.base, args.token, photos)
    else:
        rows = _run_via_testclient(photos)

    # Table
    headers = [
        "file",
        "status",
        "code",
        "analysis_source",
        "confidence",
        "brand",
        "name",
        "category",
        "ingredients_n",
        "elapsed_s",
        "has_guidance",
    ]
    print(" | ".join(headers))
    print(" | ".join("---" for _ in headers))
    for row in rows:
        print(" | ".join(str(row.get(h, "")) for h in headers))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
