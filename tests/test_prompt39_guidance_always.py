"""PROMPT 39 Part C — guidance always present on completed scans."""

from __future__ import annotations

from tests.helpers import (
    create_profile,
    login_user,
    post_scan_analyze,
    register_user,
)


def _ready(client, email: str) -> str:
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


def _assert_guidance(body: dict) -> None:
    g = body.get("guidance")
    assert isinstance(g, dict), body
    has = bool(g.get("look_for") or g.get("watch_out") or (g.get("texture_tip") or "").strip())
    assert has, g


def test_guidance_present_normal_scan(client, monkeypatch):
    token = _ready(client, "p39.g.normal@example.com")
    r = post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="en",
        ingredients_text="PRODUCT: Gel\nAqua, Glycerin",
        product_name="Gel",
    )
    assert r.status_code == 201, r.text
    _assert_guidance(r.json())


def test_guidance_present_flagged_scan(client, monkeypatch):
    monkeypatch.setattr(
        "main.analyze_ingredients",
        lambda *_a, **_k: {
            "safety_score": 3,
            "skin_type_compatibility": False,
            "harmful_ingredients": [
                {"name": "Fragrance", "reason": "irritant"},
            ],
            "medical_verdict": "Flagged.",
            "natural_tip": "",
            "product_category": "moisturizer",
            "recommended_alternatives": [],
        },
    )
    token = _ready(client, "p39.g.flag@example.com")
    r = post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="en",
        ingredients_text="PRODUCT: X\nFragrance",
        product_name="X",
    )
    assert r.status_code == 201, r.text
    _assert_guidance(r.json())
    assert any(
        "fragrance" in w.casefold() or "parfum" in w.casefold()
        for w in (r.json()["guidance"].get("watch_out") or [])
    ) or r.json()["guidance"].get("look_for")


def test_guidance_present_low_confidence_unknown_category(client, monkeypatch):
    monkeypatch.setattr(
        "main.analyze_ingredients",
        lambda *_a, **_k: {
            "safety_score": 2,
            "skin_type_compatibility": False,
            "harmful_ingredients": [],
            "medical_verdict": "Low confidence.",
            "natural_tip": "",
            "product_category": "unknown",
            "recommended_alternatives": [],
        },
    )
    token = _ready(client, "p39.g.unk@example.com")
    r = post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="ar",
        ingredients_text="PRODUCT: Mystery\nAqua",
        product_name="Mystery",
    )
    assert r.status_code == 201, r.text
    _assert_guidance(r.json())


def test_guidance_on_history_detail(client, monkeypatch):
    token = _ready(client, "p39.g.hist@example.com")
    r = post_scan_analyze(
        client,
        token,
        monkeypatch,
        language="en",
        ingredients_text="PRODUCT: Hist\nAqua, Niacinamide",
        product_name="Hist",
    )
    assert r.status_code == 201, r.text
    scan_id = r.json()["scan_id"]
    from tests.helpers import auth_header

    detail = client.get(f"/scan/history/{scan_id}", headers=auth_header(token))
    assert detail.status_code == 200, detail.text
    _assert_guidance(detail.json())
