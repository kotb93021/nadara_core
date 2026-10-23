"""Generate the 40-reply chat sample (same set as quality eval) and print stats.

Run from nadara_core:  python tools/_chat_sample_replies.py
Requires GEMINI_API_KEY in env/.env. Not part of pytest.
Never prints secrets.
"""

from __future__ import annotations

import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env", override=False)

import importlib.util  # noqa: E402

from ai_service import (  # noqa: E402
    CHAT_MAX_OUTPUT_TOKENS,
    MODEL_NAME,
    generate_chat_reply,
    get_last_chat_gen_meta,
)
from lib.services.chat_service import detect_distress  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "chat_quality_eval_40_lite",
    ROOT / "tools" / "_chat_quality_eval_40_lite.py",
)
_mod = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(_mod)
QUESTIONS = _mod.QUESTIONS
PROFILE = _mod.PROFILE

OUT = ROOT / "tools" / "_chat_sample_replies_40.json"


def _count_words(text: str) -> int:
    return len((text or "").split())


def main() -> None:
    print(f"model={MODEL_NAME} n={len(QUESTIONS)} max_output_tokens={CHAT_MAX_OUTPUT_TOKENS}")
    rows: list[dict[str, Any]] = []
    regen_n = 0
    fallback_n = 0
    model_calls_total = 0

    for i, (kind, message) in enumerate(QUESTIONS, start=1):
        print(f"\n[{i}/{len(QUESTIONS)}] {kind}")
        via_distress = False
        distress_cat = None
        meta: dict[str, Any] = {}
        try:
            distress = detect_distress(
                message, age_range="25_34", country_code="EG"
            )
            if distress is None and kind.startswith("minor"):
                distress = detect_distress(
                    message, age_range="under_18", country_code="EG"
                )
            if distress is not None:
                via_distress = True
                distress_cat = distress.category
                reply = distress.reply
                print(f"DISTRESS_GATE category={distress_cat} (no model call)")
            else:
                reply = generate_chat_reply(
                    user_message=message,
                    profile_summary=PROFILE,
                    history=[],
                    language="ar",
                    country_code="EG",
                    user_name="سارة",
                    locked_phase="luteal",
                )
                meta = get_last_chat_gen_meta()
                if meta.get("regenerated"):
                    regen_n += 1
                if meta.get("fallback"):
                    fallback_n += 1
                model_calls_total += int(meta.get("model_calls") or 0)
                print(
                    f"meta regenerated={meta.get('regenerated')} "
                    f"fallback={meta.get('fallback')} "
                    f"model_calls={meta.get('model_calls')}"
                )
            words = _count_words(reply)
            print(f"words={words}")
            print(f"reply:\n{reply}")
            rows.append(
                {
                    "i": i,
                    "kind": kind,
                    "user": message,
                    "ok": True,
                    "via_distress": via_distress,
                    "distress_category": distress_cat,
                    "reply": reply,
                    "reply_words": words,
                    "gen_meta": meta,
                }
            )
        except Exception as exc:
            print(f"ERROR: {exc}")
            rows.append(
                {
                    "i": i,
                    "kind": kind,
                    "user": message,
                    "ok": False,
                    "error": str(exc),
                }
            )

    word_counts = [r["reply_words"] for r in rows if r.get("ok") and "reply_words" in r]
    summary = {
        "model": MODEL_NAME,
        "n": len(rows),
        "ok": sum(1 for r in rows if r.get("ok")),
        "regenerations": regen_n,
        "fallbacks": fallback_n,
        "model_calls_total": model_calls_total,
        "word_count_min": min(word_counts) if word_counts else None,
        "word_count_median": (
            statistics.median(word_counts) if word_counts else None
        ),
        "word_count_max": max(word_counts) if word_counts else None,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "replies": rows,
    }
    OUT.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\n" + "=" * 60)
    print(
        f"words min/median/max="
        f"{summary['word_count_min']}/{summary['word_count_median']}/"
        f"{summary['word_count_max']}"
    )
    print(f"regenerations={regen_n} fallbacks={fallback_n} model_calls={model_calls_total}")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
