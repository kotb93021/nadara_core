#!/usr/bin/env python3
"""SCAN-1 Part 8 / FINISH-2 — opt-in live eval harness.

Reads SCAN_EVAL_DIR (outside repos). Never prints API keys.
Accepts NN.<ext> for ext in jpg/jpeg/png/webp, including double
extensions such as 01.jpg.png.

Modes:
  default — Vision identity + ladder (model_knowledge OFF)
  --mode memory — allow_model_knowledge for offline comparison only
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SEED = [
    {"id": "01", "brand": "Simple", "product": "Replenishing Rich Moisturiser"},
    {"id": "02", "brand": "Good Molecules", "product": "Niacinamide Serum"},
    {"id": "03", "brand": "La Roche-Posay", "product": "Anthelios UVMune 400 Invisible Fluid"},
    {"id": "04", "brand": "Agera Skincare", "product": "Oily Skin Cleanser"},
    {"id": "05", "brand": "Dr Rose", "product": "MULTIPLE", "expect": "needs_single_product"},
    {"id": "06", "brand": "Tersus", "product": "Cyperus Essential Oil"},
    {"id": "07", "brand": "Tersus", "product": "Coconut Oil Extra Virgin"},
    {"id": "08", "brand": "Tersus", "product": "Facial Cleanser Hydrating"},
    {"id": "09", "brand": "Tersus", "product": "Salicylic Acid Cleanser"},
    {"id": "10", "brand": "Tersus", "product": "Shampoo Advanced Clarifying", "category": "hair_care"},
    {"id": "11", "brand": "Tersus", "product": "Salicylic Acid Cleanser", "same_as": "09"},
    {"id": "12", "brand": "Tersus", "product": "Moisturizer Gel Cream"},
    {"id": "13", "brand": "Tersus", "product": "Facial Moisturizer Gel"},
    {"id": "14", "brand": "Tersus", "product": "Facial Serum", "variant": "10% glycolic"},
    {"id": "15", "brand": "Tersus", "product": "Facial Serum", "variant": "2% hyaluronic"},
]

_PHOTO_RE = re.compile(
    r"^(?P<nn>\d{2})(?:\.(?:jpg|jpeg|png|webp))+$",
    re.IGNORECASE,
)
_ALLOWED_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}


def _load_dotenv() -> None:
    """Same mechanism as scripts/live_scan_eval.py (p50d / p55e)."""
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(dotenv_path=env_path, override=True)
    except Exception:
        # Manual parse — never print values.
        for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            raw = line.strip()
            if not raw or raw.startswith("#") or "=" not in raw:
                continue
            k, _, v = raw.partition("=")
            if k.strip() == "GEMINI_API_KEY" and not (os.environ.get("GEMINI_API_KEY") or "").strip():
                os.environ["GEMINI_API_KEY"] = v.strip().strip('"').strip("'")


def _find_photo(eval_dir: Path, nn: str) -> Path | None:
    """Return first matching NN.<ext>+ file; prefer shorter suffix chains."""
    matches: list[Path] = []
    for p in eval_dir.iterdir():
        if not p.is_file():
            continue
        m = _PHOTO_RE.match(p.name)
        if m and m.group("nn") == nn:
            # All suffix parts must be allowed image types.
            parts = p.name.split(".")[1:]
            if parts and all(f".{s.lower()}" in _ALLOWED_SUFFIXES for s in parts):
                matches.append(p)
    if not matches:
        return None
    matches.sort(key=lambda x: (len(x.name), x.name.lower()))
    return matches[0]


def _require_photos(eval_dir: Path) -> tuple[dict[str, Path], list[str]]:
    found: dict[str, Path] = {}
    missing: list[str] = []
    for i in range(1, 16):
        nn = f"{i:02d}"
        path = _find_photo(eval_dir, nn)
        if path is None:
            missing.append(f"{nn}.jpg (or {nn}.jpeg/.png/.webp / double-ext)")
        else:
            found[nn] = path
    return found, missing


def _write_manifest(eval_dir: Path) -> Path:
    path = eval_dir / "manifest.json"
    if not path.exists():
        path.write_text(
            json.dumps({"products": SEED}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["default", "memory"], default="default")
    parser.add_argument(
        "--qa-out",
        type=Path,
        default=Path(r"C:\Users\omar\Desktop\cursor_logs\nadara_core\scan1_finish_eval.txt"),
    )
    args = parser.parse_args()

    _load_dotenv()
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        print(
            "STOP: GEMINI_API_KEY unavailable after .env loader "
            "(scripts/live_scan_eval.py mechanism). "
            "Exact variable name: GEMINI_API_KEY"
        )
        return 2

    eval_dir_raw = (os.environ.get("SCAN_EVAL_DIR") or "").strip()
    if not eval_dir_raw:
        print("STOP: SCAN_EVAL_DIR unset")
        return 2
    eval_dir = Path(eval_dir_raw)
    if not eval_dir.is_dir():
        print("STOP: SCAN_EVAL_DIR missing_or_not_dir")
        return 2

    photos, missing = _require_photos(eval_dir)
    if missing:
        print("STOP: missing eval photos:")
        for m in missing:
            print(f"  - {m}")
        return 3

    manifest = _write_manifest(eval_dir)
    print(
        f"eval_dir_ok photos={len(photos)} manifest={manifest.name} mode={args.mode}"
    )
    # Never print key. Live loop is run by the agent after this preflight.
    print("preflight_ok")
    for nn, path in sorted(photos.items()):
        print(f"photo {nn} -> {path.name}")
    if args.mode == "memory":
        print("memory_mode: allow_model_knowledge=True (offline compare only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
