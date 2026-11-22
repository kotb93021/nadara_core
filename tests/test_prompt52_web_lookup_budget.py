"""PROMPT 52 — cost guard for the paid grounded web step.

WEB_LOOKUP_ENABLED=false → skip web; SCAN-1 keeps model_knowledge OFF by
default, so the ladder continues to identity_only / printed-info / none.
WEB_LOOKUP_DAILY_CAP_PER_USER (default 20) → per user, per UTC day, counting
attempts that reached the grounded step. Over the cap → skip silently.
"""

from __future__ import annotations

import logging
from datetime import date

import pytest

from lib.services import ingredient_lookup_service as ils
from lib.services import web_lookup_budget as budget
from tests.helpers import auth_header, create_profile, login_user, register_user


@pytest.fixture(autouse=True)
def _fresh_budget(monkeypatch):
    monkeypatch.delenv("WEB_LOOKUP_ENABLED", raising=False)
    monkeypatch.delenv("WEB_LOOKUP_DAILY_CAP_PER_USER", raising=False)
    monkeypatch.delenv("SCAN_EVAL_FORCE_OBF_MISS", raising=False)
    budget.reset_for_tests()
    yield
    budget.reset_for_tests()


@pytest.fixture
def calls(monkeypatch):
    seen = {"web": 0, "model": 0}

    monkeypatch.setattr(ils, "lookup_local_catalog", lambda *_a, **_k: None)
    monkeypatch.setattr(ils, "lookup_open_beauty_facts", lambda *_a, **_k: None)

    def fake_web(*_a, **_k):
        seen["web"] += 1
        return None

    def fake_model(*_a, **_k):
        seen["model"] += 1
        return None

    monkeypatch.setattr(ils, "lookup_via_web_search", fake_web)
    monkeypatch.setattr(ils, "lookup_via_model_knowledge", fake_model)
    return seen


def _resolve(user_id):
    steps: list[dict] = []
    out = ils.resolve_ingredients_by_product_identity(
        "Facial Serum", "Tersus", user_id=user_id, debug_steps=steps
    )
    return out, steps


def test_defaults():
    assert budget.web_lookup_enabled() is True
    assert budget.daily_cap_per_user() == 20


def test_kill_switch_skips_web_and_falls_back(monkeypatch, calls):
    monkeypatch.setenv("WEB_LOOKUP_ENABLED", "false")
    out, steps = _resolve(1)
    assert out is None
    # SCAN-1 Decision 1: model_knowledge default OFF — not called for users.
    assert calls == {"web": 0, "model": 0}
    web_rows = [s for s in steps if s["step"] == "web_search"]
    assert web_rows and web_rows[0]["result"] == "skipped"
    assert web_rows[0]["reason"] == "disabled"
    mk_rows = [s for s in steps if s["step"] == "model_knowledge"]
    assert mk_rows and mk_rows[0]["result"] == "skipped"


def test_cap_reached_no_grounded_call(monkeypatch, calls):
    monkeypatch.setenv("WEB_LOOKUP_DAILY_CAP_PER_USER", "2")
    for _ in range(3):
        _resolve(7)
    assert calls["web"] == 2
    assert calls["model"] == 0
    _, steps = _resolve(7)
    web_rows = [s for s in steps if s["step"] == "web_search"]
    assert web_rows[0]["result"] == "skipped"
    assert web_rows[0]["reason"] == "daily_cap"


def test_counters_are_per_user(monkeypatch, calls):
    monkeypatch.setenv("WEB_LOOKUP_DAILY_CAP_PER_USER", "1")
    _resolve(1)
    _resolve(1)
    _resolve(2)
    assert calls["web"] == 2


def test_cap_resets_next_utc_day(monkeypatch, calls):
    monkeypatch.setenv("WEB_LOOKUP_DAILY_CAP_PER_USER", "1")
    monkeypatch.setattr(budget, "_utc_today", lambda: date(2026, 11, 12))
    _resolve(5)
    _resolve(5)
    assert calls["web"] == 1
    monkeypatch.setattr(budget, "_utc_today", lambda: date(2026, 11, 13))
    _resolve(5)
    assert calls["web"] == 2


def test_capped_and_daily_counter_logs_have_no_pii(monkeypatch, calls, caplog):
    monkeypatch.setenv("WEB_LOOKUP_DAILY_CAP_PER_USER", "1")
    caplog.set_level(logging.INFO)
    _resolve(424242)
    _resolve(424242)
    text = caplog.text
    assert "web_lookup_capped" in text
    assert "web_lookup_daily_count" in text
    assert "424242" not in text


def test_scan_route_passes_user_id_to_lookup(client, monkeypatch):
    class _FrontOcr:
        product_name = "Facial Serum"
        brand = "Tersus"
        ingredients_text = ""
        image_unclear = False

    seen: dict = {}

    def fake_resolve(*_a, **kwargs):
        seen.update(kwargs)
        return None

    monkeypatch.setattr("main.extract_package_from_image", lambda *_a, **_k: _FrontOcr())
    monkeypatch.setattr("main.resolve_ingredients_by_product_identity", fake_resolve)
    register_user(client, email="p52.budget@example.com")
    token = login_user(client, email="p52.budget@example.com")
    create_profile(client, token)
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files={"image": ("front.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")},
        data={"language": "en"},
    )
    assert r.status_code < 500
    assert isinstance(seen.get("user_id"), int)
