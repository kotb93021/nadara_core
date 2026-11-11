#!/usr/bin/env python3
"""Write docs/GUIDANCE_MATRIX.md from guidance_for_category (PROMPT 46C)."""

from __future__ import annotations

from pathlib import Path

from lib.services.ingredient_guidance import guidance_for_category
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES

ROOT = Path(__file__).resolve().parents[1]
SKINS = ("oily", "dry", "combination", "normal", "sensitive", "unknown")


def main() -> None:
    lines: list[str] = [
        "# Guidance matrix (PROMPT 46C)",
        "",
        "Generated from `guidance_for_category` — review wording before shipping.",
        "",
    ]
    for lang in ("en", "ar"):
        lines.append(f"## Language: {lang}")
        lines.append("")
        for cat in CANONICAL_CATEGORIES:
            for skin in SKINS:
                g = guidance_for_category(cat, skin, [], language=lang)
                lines.append(f"### {cat} × {skin} ({lang})")
                lines.append("")
                lines.append(f"- **why:** {g.get('why')}")
                lines.append(f"- **scan_next:** {g.get('scan_next')}")
                lines.append("- **look_for:**")
                for item in g.get("look_for") or []:
                    if isinstance(item, dict):
                        lines.append(
                            f"  - {item.get('ingredient_type')} — {item.get('why')}"
                        )
                    else:
                        lines.append(f"  - {item}")
                lines.append("")
    out = ROOT / "docs" / "GUIDANCE_MATRIX.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out} ({len(lines)} lines)")


if __name__ == "__main__":
    main()
