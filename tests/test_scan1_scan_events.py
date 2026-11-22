"""SCAN-1 FINISH D — scan_events on every analyze exit path (fail-first).

HMAC user_hash only; no raw ids, ingredient text, or secrets in the row.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlmodel import Session, select

from database import engine
from lib.services.scan_events import (
    REQUIRED_ANALYZE_EXIT_PATHS,
    record_scan_event,
    user_hash_for_events,
)
from models import ScanEvent, User
from tests.helpers import (
    FAKE_JPEG,
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
)


def _ready(client, email: str) -> tuple[str, int]:
    try:
        register_user(client, email=email, password="Test1234!")
    except AssertionError:
        pass
    token = login_user(client, email=email, password="Test1234!")
    try:
        create_profile(client, token)
    except AssertionError:
        pass
    with Session(engine) as s:
        set_tier(s, email=email, tier="vip", days=30)
        user = s.exec(select(User).where(User.email == email)).first()
        assert user is not None
        uid = int(user.user_id)
    return token, uid


def _long_inci(n: int) -> str:
    base = [
        "Aqua",
        "Glycerin",
        "Niacinamide",
        "Panthenol",
        "Tocopherol",
        "Phenoxyethanol",
        "Xanthan Gum",
        "Citric Acid",
        "Sodium Hyaluronate",
        "Allantoin",
        "Squalane",
        "Aloe Barbadensis Leaf Juice",
    ]
    out = []
    i = 0
    while len(out) < n:
        out.append(base[i % len(base)] if i < len(base) else f"Ingredient{i}")
        i += 1
    return ", ".join(out)


@pytest.fixture
def capture_events(monkeypatch):
    captured: list[dict] = []

    def _cap(session, **kwargs):
        captured.append(dict(kwargs))
        # Still write for DB assertions when session is real.
        return record_scan_event(session, **kwargs)

    monkeypatch.setattr("main.record_scan_event", _cap)
    monkeypatch.setattr(
        "lib.services.scan_events.record_scan_event",
        _cap,
    )
    return captured


def test_required_exit_paths_constant_lists_all():
    required = set(REQUIRED_ANALYZE_EXIT_PATHS)
    expected = {
        "verdict",
        "none",
        "needs_single_product",
        "unreadable",
        "error",
        "quota_denied",
        "cache_hit",
    }
    assert required == expected


def test_user_hash_is_hmac_not_raw_id():
    h = user_hash_for_events(42)
    assert h != "42"
    assert not h.isdigit()
    assert len(h) == 32
    assert h == user_hash_for_events(42)
    assert h != user_hash_for_events(43)


def test_analyze_exit_paths_all_record_scan_event(client, monkeypatch, capture_events):
    """Drive every required exit; fail if any path never records."""
    from lib.services import ingredient_lookup_service as ils
    from lib.services.scan_resolution import ResolutionResult

    seen_outcomes: set[str] = set()

    def _note_from_capture():
        for row in capture_events:
            seen_outcomes.add(str(row.get("outcome") or ""))

    # --- none (identity only, ladder miss) ---
    token, _uid = _ready(client, "scan1.events.none@example.com")
    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: SimpleNamespace(
            ingredients_text="",
            product_name="Unknown Serum XYZ",
            brand="NoBrandCo",
            image_unclear=False,
            distinct_product_count=1,
        ),
    )
    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        lambda *_a, **_k: None,
    )
    client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "en"},
        files={"image": ("scan.jpg", FAKE_JPEG, "image/jpeg")},
    )
    _note_from_capture()

    # --- needs_single_product ---
    token, _ = _ready(client, "scan1.events.multi@example.com")
    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: SimpleNamespace(
            ingredients_text="",
            product_name="Serum A",
            brand="Tersus",
            image_unclear=False,
            distinct_product_count=3,
        ),
    )
    client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "en"},
        files={"image": ("scan.jpg", FAKE_JPEG, "image/jpeg")},
    )
    _note_from_capture()

    # --- unreadable ---
    token, _ = _ready(client, "scan1.events.unreadable@example.com")
    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: SimpleNamespace(
            ingredients_text="",
            product_name="",
            brand="",
            image_unclear=True,
            distinct_product_count=0,
        ),
    )
    client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "en"},
        files={"image": ("scan.jpg", FAKE_JPEG, "image/jpeg")},
    )
    _note_from_capture()

    # --- error (OCR exception) ---
    token, _ = _ready(client, "scan1.events.error@example.com")

    def _boom(*_a, **_k):
        raise RuntimeError("simulated ocr failure")

    monkeypatch.setattr("main.extract_package_from_image", _boom)
    client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "en"},
        files={"image": ("scan.jpg", FAKE_JPEG, "image/jpeg")},
    )
    _note_from_capture()

    async def _fake_analyze(*_a, **_k):
        return {
            "safety_score": 8,
            "skin_type_compatibility": True,
            "harmful_ingredients": [],
            "medical_verdict": "Looks like a match for your skin.",
            "recommended_alternatives": [],
            "natural_tip": "",
            "product_category": "moisturizer",
        }

    # --- verdict (photo list) ---
    token, _ = _ready(client, "scan1.events.verdict@example.com")
    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: SimpleNamespace(
            ingredients_text=_long_inci(10),
            product_name="Gel",
            brand="CeraVe",
            image_unclear=False,
            distinct_product_count=1,
        ),
    )
    monkeypatch.setattr("main._analyze_ingredients_with_retry", _fake_analyze)
    client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "en"},
        files={"image": ("scan.jpg", FAKE_JPEG, "image/jpeg")},
    )
    _note_from_capture()

    # --- printed_info layer success → outcome verdict, basis partial ---
    token, _ = _ready(client, "scan1.events.partial@example.com")
    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: SimpleNamespace(
            ingredients_text="",
            product_name="Facial Serum 10% Glycolic",
            brand="Tersus",
            image_unclear=False,
            distinct_product_count=1,
        ),
    )

    def _printed(*_a, **_k):
        return ils.IngredientLookupResult(
            ingredients_text="Glycolic Acid",
            product_name="Facial Serum 10% Glycolic",
            brand="Tersus",
            source="printed_info",
            source_label="printed_info",
        )

    monkeypatch.setattr("main.resolve_ingredients_by_product_identity", _printed)
    monkeypatch.setattr("main._analyze_ingredients_with_retry", _fake_analyze)
    client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "en"},
        files={"image": ("scan.jpg", FAKE_JPEG, "image/jpeg")},
    )
    _note_from_capture()
    printed_rows = [
        r
        for r in capture_events
        if str(r.get("layer") or "") == "printed_info"
        or str(r.get("ingredient_basis") or "") == "partial"
    ]
    assert printed_rows, "printed_info success must record basis=partial"

    # --- quota_denied ---
    token, uid = _ready(client, "scan1.events.quota@example.com")

    def _quota(*_a, **_k):
        from fastapi import HTTPException
        from starlette import status as st

        raise HTTPException(status_code=st.HTTP_403_FORBIDDEN, detail="FEATURE_LIMIT")

    from lib.services.tier_gate import enforce_feature_access as _real_enforce

    monkeypatch.setattr("main.enforce_feature_access", _quota)
    client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "en"},
        files={"image": ("scan.jpg", FAKE_JPEG, "image/jpeg")},
    )
    _note_from_capture()
    monkeypatch.setattr("main.enforce_feature_access", _real_enforce)

    # --- cache_hit ---
    token, _ = _ready(client, "scan1.events.cache@example.com")
    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: SimpleNamespace(
            ingredients_text=_long_inci(10),
            product_name="Cached Gel",
            brand="CeraVe",
            image_unclear=False,
            distinct_product_count=1,
        ),
    )
    monkeypatch.setattr(
        "main._find_cached_scan",
        lambda *_a, **_k: SimpleNamespace(
            safety_score=8,
            skin_type_compatibility=True,
            harmful_ingredients=[],
            medical_verdict="Looks like a match for your skin.",
            natural_tip="",
            product_category="moisturizer",
            product_brand="CeraVe",
            product_name="Cached Gel",
            scan_id=999001,
        ),
    )
    client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "ar"},
        files={"image": ("scan.jpg", FAKE_JPEG, "image/jpeg")},
    )
    _note_from_capture()

    missing = set(REQUIRED_ANALYZE_EXIT_PATHS) - seen_outcomes
    assert not missing, (
        f"exit paths missing scan_events: {sorted(missing)}; "
        f"seen={sorted(seen_outcomes)}"
    )

    # Privacy: captured kwargs never include raw user id or ingredient text.
    for row in capture_events:
        assert "user_id" in row  # passed to helper
        assert "ingredients" not in str(row.get("outcome", "")).lower()
        assert "secret" not in str(row).lower()
        assert "postgresql" not in str(row).lower()


def test_record_scan_event_stores_hmac_only(session):
    record_scan_event(
        session,
        user_id=99,
        country="EG",
        outcome="none",
        layer="none",
        ingredient_basis="none",
        calls=[],
        latency_ms=12,
    )
    rows = list(session.exec(select(ScanEvent)).all())
    assert rows
    row = rows[-1]
    assert row.user_hash == user_hash_for_events(99)
    assert row.user_hash != "99"
    assert row.outcome == "none"
