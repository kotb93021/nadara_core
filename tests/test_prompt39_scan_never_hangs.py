"""PROMPT 39 Part B — scan must never hang; structured failures; save soft-fail."""

from __future__ import annotations

import asyncio
import json

import pytest

from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
)


def _ready(client, email: str) -> str:
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


def test_invalid_gemini_json_retries_once_then_structured_error(client, monkeypatch):
    calls = {"n": 0}

    def _boom(*_a, **_k):
        calls["n"] += 1
        raise json.JSONDecodeError("expecting value", "doc", 0)

    monkeypatch.setattr("main.analyze_ingredients", _boom)
    token = _ready(client, "p39.badjson@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"ingredients_text": "PRODUCT: X\nAqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, Xanthan Gum", "language": "en"},
    )
    assert r.status_code == 502, r.text
    body = r.json()
    assert body.get("code") == "server_error_retry" or (
        isinstance(body.get("detail"), dict)
        and body["detail"].get("code") == "server_error_retry"
    )
    # One retry after the first failure → 2 calls.
    assert calls["n"] == 2


def test_history_save_failure_still_returns_analysis(client, monkeypatch):
    def _ok_analyze(*_a, **_k):
        return {
            "safety_score": 7,
            "skin_type_compatibility": True,
            "harmful_ingredients": [],
            "medical_verdict": "Looks fine for a patch test first.",
            "natural_tip": "Keep it simple.",
            "product_category": "moisturizer",
            "recommended_alternatives": [],
        }

    monkeypatch.setattr("main.analyze_ingredients", _ok_analyze)

    def _fail_save(*_a, **_k):
        raise RuntimeError("simulated db write failure")

    monkeypatch.setattr("main._save_scan_result", _fail_save)
    token = _ready(client, "p39.savefail@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={
            "ingredients_text": "PRODUCT: Soft Cream\nAqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, Xanthan Gum",
            "language": "en",
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body.get("saved") is False
    assert body.get("guidance") is not None
    assert isinstance(body.get("safety_score"), int)
    assert body.get("medical_verdict")


def test_missing_product_category_column_still_returns_201(client, monkeypatch):
    """Save path must tolerate OperationalError on product_category."""
    from sqlalchemy.exc import OperationalError

    real_save = None
    import main as main_mod

    real_save = main_mod._save_scan_result

    def _save_maybe_missing_col(*args, **kwargs):
        # First attempt raises as if the column is missing; API must recover.
        raise OperationalError(
            "statement",
            {},
            Exception("no such column: scanhistory.product_category"),
        )

    monkeypatch.setattr("main._save_scan_result", _save_maybe_missing_col)
    monkeypatch.setattr(
        "main.analyze_ingredients",
        lambda *_a, **_k: {
            "safety_score": 8,
            "skin_type_compatibility": True,
            "harmful_ingredients": [],
            "medical_verdict": "ok",
            "natural_tip": "",
            "product_category": "moisturizer",
            "recommended_alternatives": [],
        },
    )
    token = _ready(client, "p39.colmiss@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"ingredients_text": "PRODUCT: Y\nAqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, Xanthan Gum", "language": "en"},
    )
    # Soft-fail save → still 201 with saved:false (same path as save failure).
    assert r.status_code == 201, r.text
    assert r.json().get("saved") is False
    _ = real_save


def test_unreadable_photo_returns_needs_better_photo(client, monkeypatch):
    class _EmptyOcr:
        product_name = ""
        brand = ""
        ingredients_text = ""

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _EmptyOcr()
    )
    token = _ready(client, "p39.nophoto@example.com")
    files = {"image": ("blur.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")}
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        files=files,
        data={"language": "en"},
    )
    assert r.status_code == 400, r.text
    body = r.json()
    code = body.get("code") or (body.get("detail") or {}).get("code")
    assert code == "needs_better_photo"


def test_scan_analyze_bounded_by_request_timeout(client, monkeypatch):
    async def _slow(*_a, **_k):
        await asyncio.sleep(120)
        return {
            "safety_score": 5,
            "skin_type_compatibility": True,
            "harmful_ingredients": [],
            "medical_verdict": "late",
            "natural_tip": "",
            "recommended_alternatives": [],
        }

    # Patch the thread wrapper path: make analyze_ingredients block forever.
    def _block(*_a, **_k):
        import time

        # Long enough to outlive the 1s wait_for; short enough for CI.
        time.sleep(3)
        return {}

    monkeypatch.setattr("main.analyze_ingredients", _block)
    # Shrink the bound for the test.
    monkeypatch.setattr("main.SCAN_ANALYZE_TIMEOUT_SECONDS", 1)
    token = _ready(client, "p39.timeout@example.com")
    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"ingredients_text": "PRODUCT: Slow\nAqua, Glycerin, Dimethicone, Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, Xanthan Gum", "language": "en"},
    )
    assert r.status_code == 504, r.text
    body = r.json()
    code = body.get("code") or (body.get("detail") or {}).get("code")
    assert code in {"scan_timeout", "server_error_retry", "server_busy"}
