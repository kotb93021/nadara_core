"""Local OCR smoke test (image forwarded as-is, no compression).

Usage (from nadara_core root, with GEMINI_API_KEY set):

    python tools/test_scan_ocr.py path/to/product.jpg
"""

from __future__ import annotations

import mimetypes
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_service import extract_package_from_image  # noqa: E402


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2

    path = Path(sys.argv[1])
    if not path.is_file():
        print(f"File not found: {path}")
        return 2

    raw = path.read_bytes()
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    print(f"path: {path}")
    print(f"bytes: {len(raw)} mime={mime}")

    result = extract_package_from_image(raw, mime)
    print(f"PRODUCT: {result.product_name or '(empty)'}")
    print(f"BRAND: {result.brand or '(empty)'}")
    print(f"IMAGE_UNCLEAR: {result.image_unclear}")
    print(f"INGREDIENTS: {result.ingredients_text or '(empty)'}")
    print("\nWatch console for [gemini_usage] op=scan_ocr ... lines.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
