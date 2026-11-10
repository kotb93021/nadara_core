#!/usr/bin/env python3
"""Regenerate PROMPT 46 contract fixtures.

Usage (from nadara_core root):
  python -m pytest tests/test_prompt46_contract_fixtures.py::test_write_contract_fixtures -q
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "tests/test_prompt46_contract_fixtures.py::test_write_contract_fixtures",
        "-q",
    ]
    print("Running:", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
