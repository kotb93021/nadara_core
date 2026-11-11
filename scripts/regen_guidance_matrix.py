#!/usr/bin/env python3
"""Regenerate docs/GUIDANCE_MATRIX.md + docs/GUIDANCE_BULLETS.md (PROMPT 46E).

Usage (from nadara_core root):
  python scripts/regen_guidance_matrix.py
"""

from __future__ import annotations

from pathlib import Path

from lib.services.ingredient_guidance import (
    _tagged_bullet_catalog,
    guidance_for_category,
)
from lib.services.routine_taxonomy import CANONICAL_CATEGORIES

ROOT = Path(__file__).resolve().parents[1]
SKINS = ("oily", "dry", "combination", "normal", "sensitive", "unknown")


def render_matrix() -> str:
    lines: list[str] = [
        "# Guidance matrix (PROMPT 46E)",
        "",
        "Generated from `guidance_for_category` — review wording before shipping.",
        "Run `python scripts/regen_guidance_matrix.py` after changing guidance data.",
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
                        label = item.get("ingredient_type")
                        why = item.get("why")
                        suffix = f" `{concept}`" if concept else ""
                        lines.append(f"  - {label} — {why}{suffix}")
                    else:
                        lines.append(f"  - {item}")
                lines.append("")
    return "\n".join(lines) + "\n"


def render_bullets() -> str:
    """One compact row per distinct catalog bullet for expert review."""
    catalog = _tagged_bullet_catalog()
    # Dedupe by (concept, type_en, frozenset categories, frozenset skins, product_use)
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
        )
        if key in seen:
            continue
        seen.add(key)
        rows.append(b)

    rows.sort(
        key=lambda b: (
            str(b.get("concept") or ""),
            str(b.get("type_en") or ""),
        )
    )

    lines: list[str] = [
        "# Guidance bullets (PROMPT 46E)",
        "",
        "One row per distinct tagged bullet. Generated — do not edit by hand.",
        "Run `python scripts/regen_guidance_matrix.py` after changing guidance data.",
        "",
        "| concept | categories | skin types | use | concerns | EN | AR | EN why | AR why | expert review |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for b in rows:
        cats = ", ".join(b.get("categories") or [])
        skins = ", ".join(b.get("skin_types") or ["*"])
        use = str(b.get("product_use") or "*")
        concerns = ", ".join(b.get("concerns") or []) or "—"
        def _cell(s: str) -> str:
            return (s or "").replace("|", "/").replace("\n", " ").strip()

        lines.append(
            "| "
            + " | ".join(
                [
                    _cell(str(b.get("concept") or "")),
                    _cell(cats),
                    _cell(skins),
                    _cell(use),
                    _cell(concerns),
                    _cell(str(b.get("type_en") or "")),
                    _cell(str(b.get("type_ar") or "")),
                    _cell(str(b.get("why_en") or "")),
                    _cell(str(b.get("why_ar") or "")),
                    "yes",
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
