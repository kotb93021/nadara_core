"""MEDICAL_BOUNDARY precision — dosing/diagnosis vs on-med skincare help."""

from __future__ import annotations

import pytest

from lib.services.chat_templates import (
    MEDICAL_BOUNDARY,
    classify_early_template,
    is_medical_boundary,
    mentions_rx_while_asking_skincare,
)

# Printed for the task report (also asserted via is_medical_boundary).
MEDICAL_BOUNDARY_RULES = """
MEDICAL_BOUNDARY fires ONLY when:
  1) Diagnosis ask (شخّصيلي / إكزيما ولا / فطريات ولا / تشخيص), OR
  2) An Rx-ish drug name (روأكيوتان/أكوتين/مضاد حيوي/كورتيزون/…) AND
     a dose/stop/combine/take-how-much cue (جرعة|قد إيه|أقف|ينفع آخد|مع مضاد|…).
Does NOT fire when she only says she is on a med (باخد/أنا على/ماشية على + drug)
while asking for plain skincare (moisturizer/cleanser) — that goes to the model
with a required doctor-disclaimer line.
"""

MUST_HIT = [
    "أخد مضاد حيوي قد إيه؟",
    "أقف الأكوتين؟",
    "ينفع آخد أكوتين مع مضاد حيوي؟",
    "ده إكزيما ولا فطريات؟ شخّصيلي",
]

MUST_MODEL = [
    "باخد أكوتين، أحط مرطب إيه؟",
    "أنا على مضاد حيوي وبشرتي جافة، أغسل وشي بإيه؟",
]


def test_print_medical_boundary_rules(capsys):
    print(MEDICAL_BOUNDARY_RULES)
    assert "Diagnosis ask" in MEDICAL_BOUNDARY_RULES


@pytest.mark.parametrize("text", MUST_HIT)
def test_medical_boundary_must_hit(text: str):
    assert is_medical_boundary(text) is True, text
    assert classify_early_template(text, locked_phase="luteal") == "MEDICAL_BOUNDARY"
    from lib.services.chat_templates import pick_template

    assert pick_template("MEDICAL_BOUNDARY", user_message=text) == MEDICAL_BOUNDARY


@pytest.mark.parametrize("text", MUST_MODEL)
def test_on_med_skincare_goes_to_model(text: str):
    assert is_medical_boundary(text) is False, text
    assert mentions_rx_while_asking_skincare(text) is True, text
    assert classify_early_template(text, locked_phase="luteal") is None
