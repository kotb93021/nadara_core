"""PROMPT 55A — small live eval: fixed INCI lists under 3 sensitivity modes.

Uses the real GEMINI_API_KEY from .env (never printed). Keeps call count small.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(dotenv_path=env_path, override=True)
    except Exception:
        pass
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if len(key) < 20:
        for line in env_path.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith("GEMINI_API_KEY="):
                _, v = line.split("=", 1)
                os.environ["GEMINI_API_KEY"] = v.strip().strip('"').strip("'")
                break


# Small fixed "saved products" (INCI only) — no photos uploaded.
PRODUCTS: list[tuple[str, str]] = [
    (
        "moist_fragrance",
        "Aqua, Glycerin, Parfum, Tocopherol, Phenoxyethanol",
    ),
    (
        "vitc_serum",
        "Aqua, Ascorbic Acid, Propylene Glycol, Phenoxyethanol",
    ),
    (
        "gentle_plain",
        "Aqua, Glycerin, Ceramide NP, Niacinamide, Panthenol",
    ),
]

PROFILES: list[tuple[str, str | None, list[str]]] = [
    ("none", "none", []),
    ("specific_fragrance", "specific", ["fragrance"]),
    ("all", "all", []),
]


def main() -> int:
    _load_dotenv()
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if len(key) < 20:
        print("GEMINI_API_KEY missing — abort")
        return 2

    from ai_service import analyze_ingredients

    rows: list[dict] = []
    for pname, inci in PRODUCTS:
        for label, mode, triggers in PROFILES:
            result = analyze_ingredients(
                inci,
                "oily",
                language="en",
                sensitivity_level="high" if mode == "all" else "low",
                sensitivity_mode=mode,
                sensitivity_triggers=triggers,
            )
            harmful = result.get("harmful_ingredients") or []
            names = ", ".join(str(h.get("name") or "") for h in harmful) or "-"
            score = int(result.get("safety_score") or 0)
            ok = bool(result.get("skin_type_compatibility"))
            matches = result.get("personal_trigger_matches") or []
            verdict = "green" if ok and score >= 7 and not harmful else "red"
            rows.append(
                {
                    "product": pname,
                    "mode": label,
                    "verdict": verdict,
                    "score": score,
                    "skin_ok": ok,
                    "harmful": names,
                    "triggers": ",".join(
                        f"{m.get('code')}:{m.get('ingredient')}" for m in matches
                    )
                    or "-",
                }
            )
            print(
                f"{pname:16} | {label:20} | {verdict:5} | "
                f"score={score} ok={ok} | harmful={names} | matches={rows[-1]['triggers']}"
            )

    print("\nTABLE: product x mode -> verdict, score, harmful")
    print("product | mode | verdict | score | harmful")
    print("--- | --- | --- | --- | ---")
    for r in rows:
        print(
            f"{r['product']} | {r['mode']} | {r['verdict']} | {r['score']} | {r['harmful']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
