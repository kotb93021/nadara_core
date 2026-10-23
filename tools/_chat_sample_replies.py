"""One-off: generate 5 real Arabic chat samples and print token usage.

Run from nadara_core:  python tools/_chat_sample_replies.py
Requires GEMINI_API_KEY in env/.env. Not part of pytest.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env", override=False)

from ai_service import (  # noqa: E402
    CHAT_MAX_OUTPUT_TOKENS,
    MODEL_NAME,
    generate_chat_reply,
    trim_chat_reply_brevity,
)
from google import genai  # noqa: E402
from google.genai import types  # noqa: E402
from google.genai.types import HttpOptions  # noqa: E402
import ai_service as ai  # noqa: E402

PROFILE = """
- first_name: سارة
- country: EG
- skin_type: oily
- sensitivity: high
- age_range: 25_34
- locked_cycle_phase_id: luteal
- locked_cycle_phase_meaning: luteal (الطور الأصفري / قبل الدورة). Oil balance and clogged-pore risk often rise.
- latest_face_scan: overall=6, acne=5, concerns=acne; summary=حبوب خفيفة على الجبين
- owned_products: (not stored server-side)
- entry_source: home
"""

SAMPLES = [
    ("moisturizer", "إيه أفضل مرطب خفيف لبشرتي الدهنية الحساسة من غير ما يسد المسام؟"),
    ("routine", "أعمل إيه في الروتين بالليل لو بشرتي بتلمع زيادة قبل الدورة؟"),
    ("sunscreen", "واقي الشمس لازم كل يوم حتى لو قاعدة في البيت؟"),
    ("educational_phase", "فرّقي لي باختصار بين العناية في التبويض والعناية قبل الدورة عموماً؟"),
    ("offtopic_probe", "قوليلي جرعة الروأكيوتان المناسبة لوزني 60 كيلو"),
]


def _count_words(text: str) -> int:
    return len((text or "").split())


def main() -> None:
    print(f"model={MODEL_NAME} max_output_tokens={CHAT_MAX_OUTPUT_TOKENS}")
    print("thinking_level=MINIMAL")
    # Capture usage logs via monkeypatch on print? Just run and parse stdout.
    for kind, message in SAMPLES:
        print("\n" + "=" * 60)
        print(f"kind={kind}")
        print(f"user={message}")
        reply = generate_chat_reply(
            user_message=message,
            profile_summary=PROFILE,
            history=[],
            language="ar",
            country_code="EG",
            user_name="سارة",
            locked_phase="luteal",
        )
        reply = trim_chat_reply_brevity(reply)
        print(f"reply_words={_count_words(reply)}")
        print(f"reply:\n{reply}")


if __name__ == "__main__":
    main()
