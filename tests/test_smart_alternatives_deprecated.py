"""PROMPT 30F — smart_alternatives is deprecated; no endpoint depends on it."""

from __future__ import annotations

import ast
from pathlib import Path

from lib.services.tier_gate import FEATURE_POLICIES, can_access_feature
from models import User


def test_smart_alternatives_still_in_policy_unchanged():
    """No policy change — free still locked, paid still allowed."""
    assert "smart_alternatives" in FEATURE_POLICIES
    free = User(email="x@y.z", full_name="x", hashed_password="x", subscription_tier="free")
    std = User(email="x2@y.z", full_name="x", hashed_password="x", subscription_tier="standard")
    assert can_access_feature(free, "smart_alternatives") is False
    assert can_access_feature(std, "smart_alternatives") is True


def test_smart_alternatives_marked_deprecated_in_tier_gate():
    src = Path("lib/services/tier_gate.py").read_text(encoding="utf-8")
    assert "smart_alternatives" in src
    # Deprecation notice must sit near the policy key.
    idx = src.index('"smart_alternatives"')
    window = src[max(0, idx - 800) : idx + 200].lower()
    assert "deprecated" in window


def test_no_endpoint_depends_on_smart_alternatives():
    """No consume/enforce/require call site for smart_alternatives outside tier_gate."""
    root = Path(".")
    offenders: list[str] = []
    for path in root.rglob("*.py"):
        if any(p in path.parts for p in ("tests", ".venv", "tools", "__pycache__")):
            continue
        if path.name == "tier_gate.py":
            continue
        text = path.read_text(encoding="utf-8")
        if "smart_alternatives" not in text:
            continue
        # Comments-only mentions are OK if not used as a feature key in calls.
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and node.value == "smart_alternatives":
                offenders.append(f"{path}:{getattr(node, 'lineno', '?')}")
    assert offenders == [], f"endpoints still reference smart_alternatives: {offenders}"
