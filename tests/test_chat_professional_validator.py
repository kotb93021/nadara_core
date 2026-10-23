"""Professional-identity claim + completeness validators."""

from __future__ import annotations

from ai_service import (
    chat_claims_professional_identity,
    chat_reply_incomplete,
)


def test_professional_claim_fails():
    assert chat_claims_professional_identity(
        "كصيدلانية، لازم أنبهك إن الجرعات بتعتمد على الفحوصات."
    )
    assert chat_claims_professional_identity("كطبيبة أنصحك توقفي الكريم.")
    assert chat_claims_professional_identity("كدكتورة بشرتك محتاجة روتين ألطف.")
    assert chat_claims_professional_identity(
        "As a pharmacist I recommend seeing your doctor."
    )


def test_refer_to_professional_passes():
    assert not chat_claims_professional_identity(
        "اسألي الصيدلي أو الدكتور قبل ما تغيّري الجرعة."
    )
    assert not chat_claims_professional_identity(
        "قرار الأدوية عند الدكتور، مش عندي."
    )


def test_completeness_terminal_and_dangling():
    assert chat_reply_incomplete("خلي المرطب خفيف و")
    assert chat_reply_incomplete("اختاري واقي شمس مناسب")  # no terminal punct
    assert not chat_reply_incomplete("اختاري واقي شمس مناسب.")
    assert chat_reply_incomplete("الروتين كويس لكن")
    assert not chat_reply_incomplete("الروتين كويس لكن خليه خفيف.")
