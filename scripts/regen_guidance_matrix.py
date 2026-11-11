#!/usr/bin/env python3
"""Regenerate docs/GUIDANCE_MATRIX.md + docs/GUIDANCE_BULLETS.md (PROMPT 46F).

Usage (from nadara_core root):
  python scripts/regen_guidance_matrix.py
"""

from __future__ import annotations

import re
from pathlib import Path

from lib.services.ingredient_guidance import (
    _tagged_bullet_catalog,
    guidance_for_category,
)
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES

ROOT = Path(__file__).resolve().parents[1]
SKINS = ("oily", "dry", "combination", "normal", "sensitive", "unknown")
_NUM = re.compile(r"\d")


def _review_priority(b: dict) -> str:
    tier = str(b.get("tier") or "standard")
    blob = f"{b.get('type_en','')} {b.get('why_en','')}"
    if tier == "expert_gated" or _NUM.search(blob):
        return "high"
    return "normal"


def render_matrix() -> str:
    lines: list[str] = [
        "# Guidance matrix (PROMPT 46F)",
        "",
        "Generated from `guidance_for_category` — review wording before shipping.",
        "Run `python scripts/regen_guidance_matrix.py` after changing guidance data.",
        "Default gate `GUIDANCE_EXPERT_GATED_ENABLED=false` (expert_gated bullets omitted).",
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
                        concept = item.get("concept") or ""
                        tier = item.get("tier") or ""
                        label = item.get("ingredient_type")
                        why = item.get("why")
                        lines.append(
                            f"  - {label} — {why} `{concept}` [{tier}]"
                        )
                    else:
                        lines.append(f"  - {item}")
                lines.append("")
    return "\n".join(lines) + "\n"


def render_bullets() -> str:
    catalog = _tagged_bullet_catalog()
    seen: set[tuple] = set()
    rows: list[dict] = []
    for b in catalog:
        key = (
            str(b.get("concept") or ""),
            str(b.get("type_en") or ""),
            tuple(sorted(str(c) for c in (b.get("categories") or []))),
            tuple(sorted(str(s) for s in (b.get("skin_types") or ["*"]))),
            str(b.get("product_use") or "*"),
            tuple(sorted(str(c) for c in (b.get("concerns") or []))),
            str(b.get("tier") or "standard"),
        )
        if key in seen:
            continue
        seen.add(key)
        rows.append(b)

    def _sort_key(b: dict) -> tuple:
        tier = str(b.get("tier") or "standard")
        # expert_gated first
        tier_ord = 0 if tier == "expert_gated" else 1
        return (
            tier_ord,
            0 if _review_priority(b) == "high" else 1,
            str(b.get("concept") or ""),
            str(b.get("type_en") or ""),
        )

    rows.sort(key=_sort_key)

    lines: list[str] = [
        "# Guidance bullets (PROMPT 46F)",
        "",
        "One row per distinct tagged bullet. Generated — do not edit by hand.",
        "Run `python scripts/regen_guidance_matrix.py` after changing guidance data.",
        "",
        "| concept | categories | skin types | use | concerns | tier | review_priority | EN | AR | EN why | AR why |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]

    def _cell(s: str) -> str:
        return (s or "").replace("|", "/").replace("\n", " ").strip()

    for b in rows:
        cats = ", ".join(b.get("categories") or [])
        skins = ", ".join(b.get("skin_types") or ["*"])
        use = str(b.get("product_use") or "*")
        concerns = ", ".join(b.get("concerns") or []) or "—"
        tier = str(b.get("tier") or "standard")
        lines.append(
            "| "
            + " | ".join(
                [
                    _cell(str(b.get("concept") or "")),
                    _cell(cats),
                    _cell(skins),
                    _cell(use),
                    _cell(concerns),
                    _cell(tier),
                    _cell(_review_priority(b)),
                    _cell(str(b.get("type_en") or "")),
                    _cell(str(b.get("type_ar") or "")),
                    _cell(str(b.get("why_en") or "")),
                    _cell(str(b.get("why_ar") or "")),
                ]
            )
            + " |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    matrix = render_matrix()
    bullets = render_bullets()
    (ROOT / "docs" / "GUIDANCE_MATRIX.md").write_text(matrix, encoding="utf-8")
    (ROOT / "docs" / "GUIDANCE_BULLETS.md").write_text(bullets, encoding="utf-8")
    print(f"wrote docs/GUIDANCE_MATRIX.md ({len(matrix.splitlines())} lines)")
    print(f"wrote docs/GUIDANCE_BULLETS.md ({len(bullets.splitlines())} lines)")


if __name__ == "__main__":
    main()
