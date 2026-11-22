"""PROMPT 46 B1 — real TestClient JSON contract fixtures + freshness check."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from lib.services.points_service import half_points
from models import FaceScan, ScanHistory
from tests.contract_normalize import stable_json
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    post_scan_analyze,
    register_user,
    set_tier,
    user_by_email,
)

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "contract"
REGEN_HINT = "run scripts/regen_contract_fixtures"
# Same instant contract_normalize uses for timestamps; points day/week keys
# derive from it so fixtures never follow the real calendar.
FIXTURE_NOW = datetime(2026, 1, 15, 12, 0, 0)


def _freeze_fixture_clock(monkeypatch) -> None:
    from lib.services import points_service

    monkeypatch.setattr(points_service, "_utcnow", lambda: FIXTURE_NOW)
    monkeypatch.setattr(
        points_service,
        "_utcnow_aware",
        lambda: FIXTURE_NOW.replace(tzinfo=timezone.utc),
    )


def _ready(client: TestClient, session: Session, email: str, tier: str = "vip") -> str:
    register_user(client, email=email, full_name="Contract User")
    set_tier(session, email=email, tier=tier)
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


def _write(name: str, payload) -> Path:
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    path = FIXTURE_DIR / name
    path.write_text(stable_json(payload), encoding="utf-8")
    return path


def _fake_analyze_factory():
    def _fake(ingredients_text: str = "", *_a, **_k) -> dict:
        text = (ingredients_text or "").lower()
        if "legacy" in text:
            return {
                "safety_score": 8,
                "skin_type_compatibility": True,
                "harmful_ingredients": [],
                "medical_verdict": "Fine for oily skin.",
                "natural_tip": "Use morning and night.",
                "product_category": "cleanser",  # legacy alias
                "recommended_alternatives": [],
            }
        if "mystery" in text or "unknowncat" in text:
            return {
                "safety_score": 7,
                "skin_type_compatibility": True,
                "harmful_ingredients": [],
                "medical_verdict": "Category unclear.",
                "natural_tip": "Re-scan if unsure.",
                "product_category": "unknown",
                "recommended_alternatives": [],
            }
        return {
            "safety_score": 8,
            "skin_type_compatibility": True,
            "harmful_ingredients": [],
            "medical_verdict": "Looks suitable for oily skin.",
            "natural_tip": "Patch test new actives.",
            "product_category": "moisturizers_barrier",
            "recommended_alternatives": [],
        }

    return _fake


def build_all_fixtures(
    client: TestClient, session: Session, monkeypatch
) -> dict[str, object]:
    """Build every contract payload via TestClient; return name→payload map."""
    _freeze_fixture_clock(monkeypatch)
    monkeypatch.setattr("main.analyze_ingredients", _fake_analyze_factory())
    monkeypatch.setattr(
        "main.generate_daily_tip",
        lambda *_a, **_k: "Drink water and use sunscreen today.",
    )
    monkeypatch.setattr(
        "main.generate_settled_reply",
        lambda *a, **k: "Look for a light gel with ceramides.",
    )

    out: dict[str, object] = {}

    # PROMPT 46F — default fixtures with expert gate OFF.
    monkeypatch.setenv("GUIDANCE_EXPERT_GATED_ENABLED", "false")

    # Full INCI (≥ MIN_INGREDIENTS_FOR_VERDICT) so normal fixtures stay scored.
    _full_inci = (
        "Aqua, Glycerin, Ceramide NP, Dimethicone, Sodium Hyaluronate, "
        "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
        "Cetyl Alcohol, Stearic Acid, Xanthan Gum"
    )

    # --- product scan normal (ar + en) ---
    for lang in ("en", "ar"):
        tok = _ready(client, session, f"p46.scan.normal.{lang}@example.com")
        r = post_scan_analyze(
            client,
            tok,
            monkeypatch,
            language=lang,
            ingredients_text=_full_inci,
            product_name="Soft Cream",
        )
        assert r.status_code in {200, 201}, r.text
        out[f"product_scan_result_normal_{lang}.json"] = r.json()

    # --- product scan normal EN with expert gate ON (extra fixture) ---
    monkeypatch.setenv("GUIDANCE_EXPERT_GATED_ENABLED", "true")
    tok = _ready(client, session, "p46.scan.normal.gated.en@example.com")
    r = post_scan_analyze(
        client,
        tok,
        monkeypatch,
        language="en",
        ingredients_text=_full_inci,
        product_name="Soft Cream",
    )
    assert r.status_code in {200, 201}, r.text
    out["product_scan_result_normal_gated_en.json"] = r.json()
    monkeypatch.setenv("GUIDANCE_EXPERT_GATED_ENABLED", "false")

    # --- needs_better_photo ---
    class _EmptyOcr:
        product_name = ""
        brand = ""
        ingredients_text = ""

    monkeypatch.setattr(
        "main.extract_package_from_image", lambda *_a, **_k: _EmptyOcr()
    )
    for lang in ("en", "ar"):
        tok = _ready(client, session, f"p46.scan.photo.{lang}@example.com")
        r = client.post(
            "/scan/analyze",
            headers=auth_header(tok),
            data={"language": lang},
            files={"image": ("blur.jpg", BytesIO(b"xx"), "image/jpeg")},
        )
        assert r.status_code >= 400, r.text
        body = r.json()
        assert body.get("code") == "needs_better_photo", body
        assert isinstance(body.get("guidance"), dict), body
        assert body["guidance"].get("look_for"), body
        out[f"product_scan_result_needs_better_photo_{lang}.json"] = body

    # --- scan_timeout / AI failure (PROMPT 46B — guidance on every scan error) ---
    import asyncio

    async def _timeout(*_a, **_k):
        raise asyncio.TimeoutError()

    # SCAN-1: AR path may hit cross-user cache before analyze; force miss so
    # the timeout/error fixtures actually exercise the error exits.
    monkeypatch.setattr("main._find_cached_scan", lambda *_a, **_k: None)
    monkeypatch.setattr("main._analyze_ingredients_with_retry", _timeout)
    for lang in ("en", "ar"):
        tok = _ready(client, session, f"p46.scan.timeout.{lang}@example.com")
        r = post_scan_analyze(
            client,
            tok,
            monkeypatch,
            language=lang,
            ingredients_text=_full_inci,
            product_name="Timeout Cream",
        )
        assert r.status_code == 504, r.text
        body = r.json()
        assert body.get("code") == "scan_timeout", body
        assert isinstance(body.get("guidance"), dict), body
        assert body["guidance"].get("look_for"), body
        out[f"product_scan_result_scan_timeout_{lang}.json"] = body

    async def _boom(*_a, **_k):
        raise RuntimeError("ai down")

    monkeypatch.setattr("main._analyze_ingredients_with_retry", _boom)
    for lang in ("en", "ar"):
        tok = _ready(client, session, f"p46.scan.ai.{lang}@example.com")
        r = post_scan_analyze(
            client,
            tok,
            monkeypatch,
            language=lang,
            ingredients_text=_full_inci,
            product_name="Boom Serum",
        )
        assert r.status_code == 502, r.text
        body = r.json()
        assert body.get("code") == "server_error_retry", body
        assert isinstance(body.get("guidance"), dict), body
        assert body["guidance"].get("look_for"), body
        out[f"product_scan_result_server_error_{lang}.json"] = body

    # Restore successful analyze path for later fixtures.
    _fake = _fake_analyze_factory()
    monkeypatch.setattr("main.analyze_ingredients", _fake)

    async def _retry_ok(*args, **kwargs):
        return await asyncio.to_thread(_fake, *args, **kwargs)

    monkeypatch.setattr("main._analyze_ingredients_with_retry", _retry_ok)

    # --- scan history (brand + type display) ---
    for lang in ("en", "ar"):
        email = f"p46.hist.{lang}@example.com"
        tok = _ready(client, session, email)
        # History is rendered in the stored user language (no request param).
        lr = client.put(
            "/api/v1/me/language",
            headers=auth_header(tok),
            json={"language": lang},
        )
        assert lr.status_code == 200, lr.text
        user = user_by_email(session, email)
        session.add(
            ScanHistory(
                user_id=user.user_id,
                ingredients_text="PRODUCT: Hist Gel\nBRAND: Acme\nAqua, Glycerin",
                skin_type="oily",
                ingredients_hash=f"p46-hist-{lang}",
                compatibility_score=0.8,
                safety_score=8,
                skin_type_compatibility=True,
                harmful_ingredients=[],
                medical_verdict="",
                recommended_alternatives=[],
                natural_tip="",
                product_category="cleansers_removers",
                product_brand="Acme",
                product_name="Hist Gel",
                scan_date=datetime.utcnow(),
            )
        )
        session.commit()
        r = client.get(
            "/scan/history",
            headers=auth_header(tok),
            params={"language": lang} if False else None,
        )
        assert r.status_code == 200, r.text
        out[f"scan_history_list_{lang}.json"] = r.json()

    # --- routine candidates (legacy + unknown) ---
    # PROMPT 55D: default (no flag) = pre-55B passed-only; include_all=true = 55B.
    for lang in ("en", "ar"):
        email = f"p46.cand.{lang}@example.com"
        tok = _ready(client, session, email)
        # seed via scans (passed + one red + one no-verdict for the include_all fixture)
        # Keep "legacy" / "unknowncat" tokens in INCI so _fake_analyze_factory categories stick.
        for pname, ings in (
            (
                "Legacy Wash",
                "Aqua, Cocamidopropyl Betaine, Glycerin, Dimethicone, "
                "Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, "
                "Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, legacy",
            ),
            (
                "Mystery unknowncat",
                "Aqua, Cyclopentasiloxane, Glycerin, Dimethicone, "
                "Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, "
                "Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, unknowncat",
            ),
            (
                "Soft Cream",
                "Aqua, Glycerin, Ceramide NP, Dimethicone, Sodium Hyaluronate, "
                "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
                "Cetyl Alcohol, Stearic Acid, Xanthan Gum",
            ),
        ):
            r = post_scan_analyze(
                client,
                tok,
                monkeypatch,
                language=lang,
                ingredients_text=ings,
                product_name=pname,
            )
            assert r.status_code in {200, 201}, r.text
        uid = user_by_email(session, email).user_id
        session.add(
            ScanHistory(
                user_id=uid,
                ingredients_text="PRODUCT: Red Serum\nAqua, Alcohol Denat",
                skin_type="oily",
                ingredients_hash=f"red-{lang}",
                compatibility_score=0.3,
                safety_score=3,
                skin_type_compatibility=False,
                harmful_ingredients=[
                    {"name": "Alcohol Denat", "reason": "drying"}
                ],
                medical_verdict="",
                recommended_alternatives=[],
                natural_tip="",
                product_category="serums_treatments",
                product_brand="Brand",
                product_name="Red Serum",
                scan_date=FIXTURE_NOW.replace(tzinfo=None),
            )
        )
        session.add(
            ScanHistory(
                user_id=uid,
                ingredients_text="PRODUCT: Identity Only\nINGREDIENTS:",
                skin_type="oily",
                ingredients_hash=f"nov-{lang}",
                compatibility_score=0.0,
                safety_score=0,
                skin_type_compatibility=False,
                harmful_ingredients=[],
                medical_verdict="",
                recommended_alternatives=[],
                natural_tip="",
                product_category="toners_mists",
                product_brand="Brand",
                product_name="Identity Only",
                analysis_source="identity_only",
                scan_date=FIXTURE_NOW.replace(tzinfo=None),
            )
        )
        session.commit()
        r = client.get(
            "/api/v1/routine/candidates",
            headers=auth_header(tok),
            params={"language": lang},
        )
        assert r.status_code == 200, r.text
        out[f"routine_candidates_{lang}.json"] = r.json()
        r_all = client.get(
            "/api/v1/routine/candidates",
            headers=auth_header(tok),
            params={"language": lang, "include_all_scans": "true"},
        )
        assert r_all.status_code == 200, r_all.text
        out[f"routine_candidates_include_all_{lang}.json"] = r_all.json()

    # --- routine goals with / without face scan ---
    for lang in ("en", "ar"):
        email = f"p46.goals.none.{lang}@example.com"
        tok = _ready(client, session, email)
        r = client.get("/api/v1/routine/goals", headers=auth_header(tok))
        assert r.status_code == 200, r.text
        out[f"routine_goals_without_face_scan_{lang}.json"] = r.json()

        email2 = f"p46.goals.face.{lang}@example.com"
        tok2 = _ready(client, session, email2)
        u2 = user_by_email(session, email2)
        session.add(
            FaceScan(
                user_id=u2.user_id,
                acne_score=6,
                pigmentation_score=5,
                radiance_score=6,
                overall_score=6.5,
                summary="scan",
                advice="advice",
                concerns=["acne", "dullness"],
                scan_date=datetime.utcnow(),
            )
        )
        session.commit()
        r = client.get("/api/v1/routine/goals", headers=auth_header(tok2))
        assert r.status_code == 200, r.text
        out[f"routine_goals_with_face_scan_{lang}.json"] = r.json()

    # --- routine generate-from-products ---
    for lang in ("en", "ar"):
        email = f"p46.gen.{lang}@example.com"
        tok = _ready(client, session, email)
        scan_ids = []
        for pname, ings in (
            (
                "Legacy Wash",
                "Aqua, Cocamidopropyl Betaine, Glycerin, Dimethicone, "
                "Sodium Hyaluronate, Phenoxyethanol, Carbomer, Tocopherol, "
                "Panthenol, Niacinamide, Cetyl Alcohol, Stearic Acid, legacy",
            ),
            (
                "Soft Cream",
                "Aqua, Glycerin, Ceramide NP, Dimethicone, Sodium Hyaluronate, "
                "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
                "Cetyl Alcohol, Stearic Acid, Xanthan Gum",
            ),
        ):
            r = post_scan_analyze(
                client,
                tok,
                monkeypatch,
                language=lang,
                ingredients_text=ings,
                product_name=pname,
            )
            assert r.status_code in {200, 201}, r.text
            scan_ids.append(r.json()["scan_id"])
        r = client.post(
            "/routine/from-products",
            headers=auth_header(tok),
            json={
                "product_ids": scan_ids,
                "goals": ["hydration", "barrier"],
                "language": lang,
            },
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body.get("missing") is not None
        out[f"routine_generate_from_products_{lang}.json"] = body

    # --- PATCH scan category ---
    for lang in ("en", "ar"):
        email = f"p46.patch.{lang}@example.com"
        tok = _ready(client, session, email)
        # PATCH renders in the stored user language (no request param).
        lr = client.put(
            "/api/v1/me/language",
            headers=auth_header(tok),
            json={"language": lang},
        )
        assert lr.status_code == 200, lr.text
        r = post_scan_analyze(
            client,
            tok,
            monkeypatch,
            language=lang,
            ingredients_text=_full_inci,
            product_name="Patch Me",
        )
        assert r.status_code in {200, 201}, r.text
        sid = r.json()["scan_id"]
        r = client.patch(
            f"/scan/history/{sid}",
            headers=auth_header(tok),
            json={"product_category": "serums_treatments", "display_name": "My Serum"},
        )
        assert r.status_code == 200, r.text
        out[f"patch_scan_category_{lang}.json"] = r.json()

    # --- daily tip ---
    for lang in ("en", "ar"):
        tok = _ready(client, session, f"p46.tip.{lang}@example.com")
        r = client.get(
            "/insights/today",
            headers=auth_header(tok),
            params={
                "language": lang,
                "local_date": "2026-01-15",
                "tz_offset_minutes": 120,
            },
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body.get("local_date") == "2026-01-15"
        out[f"daily_tip_{lang}.json"] = body

    # --- points rules + summary (halving) ---
    assert half_points(5) == 3
    assert half_points(3) == 2
    assert half_points(1) == 1
    tok = _ready(client, session, "p46.points@example.com")
    r = client.get("/api/v1/points/rules", headers=auth_header(tok))
    assert r.status_code == 200, r.text
    rules = r.json()
    by_type = {row["event_type"]: row["points"] for row in rules}
    # app_open was 5 → 3 after halving
    if "app_open" in by_type:
        assert by_type["app_open"] == 3
    if "scan_daily" in by_type:
        assert by_type["scan_daily"] == 2  # was 3
    out["points_rules.json"] = rules

    r = client.get("/api/v1/points/summary", headers=auth_header(tok))
    assert r.status_code == 200, r.text
    out["points_summary.json"] = r.json()

    # --- rewards ---
    for lang in ("en", "ar"):
        tok = _ready(client, session, f"p46.rewards.{lang}@example.com")
        r = client.get(
            "/api/v1/rewards",
            headers=auth_header(tok),
            params={"language": lang},
        )
        assert r.status_code == 200, r.text
        out[f"rewards_list_{lang}.json"] = r.json()

    # --- care course current active + none ---
    out["care_course_current_none.json"] = None
    tok_none = _ready(client, session, "p46.course.none@example.com")
    r = client.get("/api/v1/care-course/current", headers=auth_header(tok_none))
    assert r.status_code == 200
    # FastAPI may return null body
    raw = r.content
    out["care_course_current_none.json"] = (
        None if not raw or raw.strip() in {b"null", b""} else r.json()
    )

    for lang in ("en", "ar"):
        email = f"p46.course.active.{lang}@example.com"
        tok = _ready(client, session, email)
        u = user_by_email(session, email)
        session.add(
            FaceScan(
                user_id=u.user_id,
                acne_score=7,
                pigmentation_score=6,
                radiance_score=6,
                overall_score=6.2,
                summary="scan",
                advice="advice",
                concerns=["acne", "dryness"],
                scan_date=datetime.utcnow(),
            )
        )
        session.commit()
        r = client.post(
            "/api/v1/care-course/start",
            headers=auth_header(tok),
            json={"language": lang},
        )
        assert r.status_code == 200, r.text
        r = client.get("/api/v1/care-course/current", headers=auth_header(tok))
        assert r.status_code == 200, r.text
        out[f"care_course_current_active_{lang}.json"] = r.json()

    # --- chat status greeting ---
    for lang in ("en", "ar"):
        tok = _ready(client, session, f"p46.chat.{lang}@example.com")
        r = client.get(
            "/api/v1/chat/status",
            headers=auth_header(tok),
            params={"language": lang, "context_type": "home"},
        )
        assert r.status_code == 200, r.text
        out[f"chat_status_greeting_{lang}.json"] = r.json()

    # --- chat error codes ---
    tok = _ready(client, session, "p46.chat.err@example.com")
    errors = {}
    r = client.post(
        "/api/v1/chat/messages",
        headers=auth_header(tok),
        json={"message": "", "language": "en"},
    )
    errors["empty_message"] = {"status": r.status_code, "body": r.json()}
    r = client.post(
        "/api/v1/chat/messages",
        headers=auth_header(tok),
        json={"message": "x" * 5000, "language": "en"},
    )
    errors["message_too_long"] = {"status": r.status_code, "body": r.json()}
    out["chat_error_codes.json"] = errors

    # --- chat send success (PROMPT 55D — additive messages) ---
    for lang in ("en", "ar"):
        email = f"p46.chat.send.{lang}@example.com"
        tok = _ready(client, session, email)
        m1 = (
            "Parfum is flagged for you."
            if lang == "en"
            else "فيه عطر مقلق بالنسبالك."
        )
        m2 = (
            "Want a gentler idea?"
            if lang == "en"
            else "عايزة فكرة ألطف؟"
        )

        def _make_fake(a: str, b: str):
            def _fake_settled(*_a, **_k):
                import ai_service as _ai

                _ai._last_chat_messages = [a, b]
                return f"{a}\n\n{b}"

            return _fake_settled

        monkeypatch.setattr("main.generate_settled_reply", _make_fake(m1, m2))
        r = client.post(
            "/api/v1/chat/messages",
            headers=auth_header(tok),
            json={
                "message": "Is this ok?" if lang == "en" else "هل ده مناسب؟",
                "language": lang,
                "source": "home",
            },
        )
        assert r.status_code == 200, r.text
        out[f"chat_send_{lang}.json"] = r.json()

    return out


def test_half_points_ceil_examples():
    assert half_points(5) == 3
    assert half_points(3) == 2
    assert half_points(1) == 1


def test_write_contract_fixtures(client: TestClient, session: Session, monkeypatch):
    payloads = build_all_fixtures(client, session, monkeypatch)
    assert payloads
    for name, payload in payloads.items():
        _write(name, payload)
    # sanity
    assert (FIXTURE_DIR / "points_rules.json").is_file()
    assert (FIXTURE_DIR / "care_course_current_active_en.json").is_file()


def test_contract_fixtures_up_to_date(client: TestClient, session: Session, monkeypatch):
    if not FIXTURE_DIR.exists() or not any(FIXTURE_DIR.glob("*.json")):
        pytest.skip("fixtures not written yet — run test_write_contract_fixtures first")
    payloads = build_all_fixtures(client, session, monkeypatch)
    stale: list[str] = []
    for name, payload in payloads.items():
        path = FIXTURE_DIR / name
        expected = stable_json(payload)
        if not path.is_file():
            stale.append(f"missing:{name}")
            continue
        actual = path.read_text(encoding="utf-8")
        if actual != expected:
            stale.append(name)
    assert not stale, f"{REGEN_HINT} — stale: {stale}"
