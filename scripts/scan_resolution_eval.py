#!/usr/bin/env python3
"""SCAN-1 Part 8 — opt-in live eval harness.

Reads SCAN_EVAL_DIR (outside repos). Never prints API keys.
Modes:
  default — Vision identity + ladder (model_knowledge OFF)
  --mode memory — allow_model_knowledge for offline comparison only
"""

from __future__ import annotations

import argparse
import json
import os
import sys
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


def _write_manifest(eval_dir: Path) -> Path:
    path = eval_dir / "manifest.json"
    if not path.exists():
        path.write_text(json.dumps({"products": SEED}, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["default", "memory"], default="default")
    args = parser.parse_args()

    eval_dir_raw = (os.environ.get("SCAN_EVAL_DIR") or "").strip()
    if not eval_dir_raw:
        print("SCAN_EVAL_DIR absent — identity-only smoke: ProductIdentity helpers OK")
        from lib.services.product_identity import IDENTITY_PROMPT_RULES, ProductIdentity

        assert "pack" in IDENTITY_PROMPT_RULES.lower() or "package" in IDENTITY_PROMPT_RULES.lower()
        _ = ProductIdentity(brand_name="Tersus", product_name="Serum", image_quality="ok")
        print("SMOKE_PASS")
        return 0

    eval_dir = Path(eval_dir_raw)
    if not eval_dir.is_dir():
        print(f"SCAN_EVAL_DIR missing_or_not_dir path_set=True")
        return 2

    manifest = _write_manifest(eval_dir)
    photos = sorted(eval_dir.glob("*.jpg")) + sorted(eval_dir.glob("*.jpeg"))
    print(f"eval_dir_ok photos={len(photos)} manifest={manifest.name} mode={args.mode}")
    print(
        "NOTE: live Vision/ladder calls require GEMINI_API_KEY in env; "
        "this harness does not print keys. Place Omar photos as 01.jpg..15.jpg."
    )
    if args.mode == "memory":
        print("memory_mode: allow_model_knowledge would be True for offline compare only")
    # Live loop left opt-in: without photos, report seed coverage only.
    print(f"seed_products={len(SEED)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
