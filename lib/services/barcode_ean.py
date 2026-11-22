"""EAN-13 checksum helpers (SCAN-1)."""

from __future__ import annotations


def is_valid_ean13(digits: str | None) -> bool:
    raw = "".join(ch for ch in str(digits or "") if ch.isdigit())
    if len(raw) != 13:
        return False
    total = 0
    for i, ch in enumerate(raw[:-1]):
        n = int(ch)
        total += n if (i % 2 == 0) else n * 3
    check = (10 - (total % 10)) % 10
    return check == int(raw[-1])
