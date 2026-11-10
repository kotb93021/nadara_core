"""PROMPT 46 D3 — deprecated skin-type/analyze logs + counter."""

from __future__ import annotations

from io import BytesIO

from fastapi.testclient import TestClient
from sqlmodel import Session

import main as main_mod
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
)


def test_skin_type_analyze_increments_counter_and_warns(
    client: TestClient, session: Session, monkeypatch, caplog
):
    before = main_mod.SKIN_TYPE_ANALYZE_DEPRECATED_CALLS
    monkeypatch.setattr(
        "main.analyze_skin_type",
        lambda *_a, **_k: {
            "skin_type": "oily",
            "sensitivity_level": "medium",
            "confidence": 80,
            "note": "ok",
        },
    )
    email = "p46.deprecate.skin@example.com"
    register_user(client, email=email)
    set_tier(session, email=email, tier="standard")
    token = login_user(client, email=email)
    create_profile(client, token)

    with caplog.at_level("WARNING"):
        r = client.post(
            "/skin-type/analyze",
            headers=auth_header(token),
            data={"language": "en"},
            files={"image": ("face.jpg", BytesIO(b"fake-bytes"), "image/jpeg")},
        )
    assert r.status_code in {200, 201, 400, 502}, r.text
    assert main_mod.SKIN_TYPE_ANALYZE_DEPRECATED_CALLS == before + 1
    assert any("DEPRECATED" in rec.message for rec in caplog.records)
    # Never log image bytes.
    assert not any(b"fake-bytes" in (rec.message.encode() if isinstance(rec.message, str) else b"") for rec in caplog.records)
