"""Print conflict-checker rules for human review. No code changes to rules."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lib.services.conflict_checker_service import CONFLICT_RULES, FAMILIES  # noqa: E402

REVIEW_FLAGS = {
    frozenset({"vitamin_c_direct", "niacinamide"}): (
        "OUTDATED / OVER-CAUTIOUS — Vitamin C + niacinamide are generally "
        "compatible in modern formulas; separating AM/PM is a sensitive-skin "
        "precaution, not a hard conflict."
    ),
}


def main() -> None:
    print("=== CONFLICT CHECKER RULES (review only; no code change) ===\n")
    for i, rule in enumerate(CONFLICT_RULES, 1):
        pair = frozenset({rule.family_a, rule.family_b})
        flag = REVIEW_FLAGS.get(pair)
        print(f"{i}. {rule.family_a}  +  {rule.family_b}")
        print(f"   severity: {rule.severity}")
        print(f"   AR: {rule.reason_ar}")
        print(f"   EN: {rule.reason_en}")
        if flag:
            print(f"   FLAG: {flag}")
        print()
    print("=== FAMILIES ===\n")
    for fam in FAMILIES:
        aliases = ", ".join(fam.aliases[:10])
        if len(fam.aliases) > 10:
            aliases += ", …"
        print(f"- {fam.key}: {fam.label_en} / {fam.label_ar}")
        print(f"  aliases: {aliases}")


if __name__ == "__main__":
    main()
