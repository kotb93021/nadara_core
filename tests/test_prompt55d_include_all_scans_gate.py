"""PROMPT 55D STEP 1 — include_all_scans gate (fail-first).

Absent/false = EXACT pre-55B (passed-only candidates; red not eligible).
true = 55B (list all; red selectable with caution).
"""

from __future__ import annotations

from datetime import datetime

import ai_service
from lib.services.routine_candidates import build_routine_candidates
from lib.services.routine_from_products_v2 import partition_owned_products_by_ids
from tests.helpers import auth_header, set_tier
from tests.test_prompt42a_routine_v2 import _paid, _seed_scan, _user_id

RED_FLAGS = [{"name": "Alcohol Denat", "reason": "drying"}]


class _Scan:
    def __init__(
        self,
        scan_id,
        *,
        score=8,
        skin_ok=True,
        harmful=None,
        ingredients="PRODUCT: X\nAqua, Glycerin",
        analysis_source=None,
        category="cleansers_removers",
        name="Product",
    ):
        self.scan_id = scan_id
        self.safety_score = score
        self.skin_type_compatibility = skin_ok
        self.harmful_ingredients = harmful or []
        self.ingredients_text = ingredients
        self.analysis_source = analysis_source
        self.product_category = category
        self.product_brand = "Brand"
        self.product_name = name
        self.custom_display_name = name
        self.scan_date = datetime.utcnow()


def _offered_ids(payload: dict) -> set[int]:
    ids: set[int] = set()
    cats = payload.get("categories") or {}
    if isinstance(cats, dict):
        for rows in cats.values():
            for row in rows or []:
                sid = row.get("scan_id") or row.get("id")
                if sid:
                    ids.add(int(sid))
    for row in payload.get("unknown_category") or []:
        sid = row.get("scan_id") or row.get("id")
        if sid:
            ids.add(int(sid))
    return ids


def _seed_no_verdict(session, uid, *, label: str, category: str):
    row = _seed_scan(
        session,
        uid,
        label=label,
        safety_score=0,
        skin_ok=False,
        category=category,
        ingredients_extra="INGREDIENTS:",
    )
    row.analysis_source = "identity_only"
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


# --- unit: candidates -----------------------------------------------------------


def test_candidates_default_excludes_red_and_no_verdict(session, client):
    """Absent flag = pre-55B: only passed scans in the list."""
    email = "gate-cand-default@example.com"
    _paid(client, session, email)
    uid = _user_id(session, email)
    green = _seed_scan(
        session, uid, label="Green Cleanser", category="cleansers_removers",
        safety_score=9,
    )
    red = _seed_scan(
        session,
        uid,
        label="Red Serum",
        category="serums_treatments",
        safety_score=3,
        skin_ok=False,
        harmful=RED_FLAGS,
    )
    no_v = _seed_no_verdict(
        session, uid, label="Identity Only", category="toners_mists"
    )

    out = build_routine_candidates(session, user_id=uid, language="en")
    ids = _offered_ids(out)
    assert green.scan_id in ids
    assert red.scan_id not in ids, "pre-55B: red must not appear without flag"
    assert no_v.scan_id not in ids, "pre-55B: no-verdict must not appear"
    assert out.get("excluded_count", 0) >= 2


def test_candidates_include_all_true_lists_red_selectable(session, client):
    email = "gate-cand-true@example.com"
    _paid(client, session, email)
    uid = _user_id(session, email)
    green = _seed_scan(
        session, uid, label="Green", category="cleansers_removers", safety_score=9
    )
    red = _seed_scan(
        session,
        uid,
        label="Red",
        category="serums_treatments",
        safety_score=3,
        skin_ok=False,
        harmful=RED_FLAGS,
    )
    no_v = _seed_no_verdict(session, uid, label="NoVerdict", category="toners_mists")

    out = build_routine_candidates(
        session, user_id=uid, language="en", include_all_scans=True
    )
    ids = _offered_ids(out)
    assert green.scan_id in ids and red.scan_id in ids and no_v.scan_id in ids

    by_id = {}
    for rows in (out.get("categories") or {}).values():
        for row in rows or []:
            by_id[int(row["scan_id"])] = row
    for row in out.get("unknown_category") or []:
        by_id[int(row["scan_id"])] = row

    assert by_id[red.scan_id]["passed"] is False
    assert by_id[red.scan_id]["selectable"] is True
    assert by_id[no_v.scan_id]["selectable"] is False
    assert by_id[no_v.scan_id]["has_verdict"] is False


# --- unit: partition ------------------------------------------------------------


def test_partition_default_excludes_red():
    scans = {
        1: _Scan(1, name="Green", ingredients="PRODUCT: Green\nAqua"),
        2: _Scan(
            2,
            score=3,
            skin_ok=False,
            harmful=RED_FLAGS,
            name="Red",
            ingredients="PRODUCT: Red\nAqua, Alcohol Denat",
        ),
        3: _Scan(
            3,
            score=0,
            skin_ok=False,
            analysis_source="identity_only",
            name="Mystery",
            ingredients="PRODUCT: Mystery\nINGREDIENTS:",
        ),
    }
    out = partition_owned_products_by_ids(
        [1, 2, 3], scans_by_id=scans, include_all_scans=False
    )
    eligible_ids = {int(e["id"]) for e in out["eligible"]}
    assert eligible_ids == {1}
    assert 2 in out["excluded_ids"]
    assert 3 in out["excluded_ids"]


def test_partition_include_all_keeps_red_drops_no_verdict():
    scans = {
        1: _Scan(1, name="Green", ingredients="PRODUCT: Green\nAqua"),
        2: _Scan(
            2,
            score=3,
            skin_ok=False,
            harmful=RED_FLAGS,
            name="Red",
            ingredients="PRODUCT: Red\nAqua, Alcohol Denat",
        ),
        3: _Scan(
            3,
            score=0,
            skin_ok=False,
            analysis_source="identity_only",
            name="Mystery",
            ingredients="PRODUCT: Mystery\nINGREDIENTS:",
        ),
    }
    out = partition_owned_products_by_ids(
        [1, 2, 3], scans_by_id=scans, include_all_scans=True
    )
    eligible_ids = {int(e["id"]) for e in out["eligible"]}
    assert eligible_ids == {1, 2}
    assert 3 in out["excluded_ids"]


# --- HTTP API -------------------------------------------------------------------


def test_api_candidates_without_flag_matches_pre55b(client, session):
    email = "gate-api-cand@example.com"
    tok = _paid(client, session, email)
    uid = _user_id(session, email)
    set_tier(session, email=email, tier="vip")
    green = _seed_scan(
        session, uid, label="Pass Gel", category="moisturizers_barrier",
        safety_score=9,
    )
    red = _seed_scan(
        session,
        uid,
        label="Fail Oil",
        category="serums_treatments",
        safety_score=2,
        skin_ok=False,
        harmful=RED_FLAGS,
    )
    no_v = _seed_no_verdict(session, uid, label="Partial", category="eye_care")

    r = client.get(
        "/api/v1/routine/candidates",
        headers=auth_header(tok),
        params={"language": "en"},
    )
    assert r.status_code == 200, r.text
    ids = _offered_ids(r.json())
    assert green.scan_id in ids
    assert red.scan_id not in ids
    assert no_v.scan_id not in ids


def test_api_candidates_with_flag_includes_red(client, session):
    email = "gate-api-cand-true@example.com"
    tok = _paid(client, session, email)
    uid = _user_id(session, email)
    set_tier(session, email=email, tier="vip")
    green = _seed_scan(
        session, uid, label="Pass", category="cleansers_removers", safety_score=9
    )
    red = _seed_scan(
        session,
        uid,
        label="Red",
        category="serums_treatments",
        safety_score=2,
        skin_ok=False,
        harmful=RED_FLAGS,
    )

    r = client.get(
        "/api/v1/routine/candidates",
        headers=auth_header(tok),
        params={"language": "en", "include_all_scans": "true"},
    )
    assert r.status_code == 200, r.text
    ids = _offered_ids(r.json())
    assert green.scan_id in ids and red.scan_id in ids


def test_api_generate_without_flag_drops_red(client, session, monkeypatch):
    email = "gate-api-gen@example.com"
    tok = _paid(client, session, email)
    uid = _user_id(session, email)
    set_tier(session, email=email, tier="vip")
    green = _seed_scan(
        session, uid, label="Foam Cleanser", category="cleansers_removers",
        safety_score=9,
    )
    red = _seed_scan(
        session,
        uid,
        label="Harsh Toner",
        category="toners_mists",
        safety_score=3,
        skin_ok=False,
        harmful=RED_FLAGS,
    )

    captured: list[list[str]] = []

    def fake_gen(skin_type, product_names, language="ar", **kwargs):
        captured.append(list(product_names))
        return {
            "morning_steps": [f"{n} — use" for n in product_names],
            "night_steps": [f"{n} — use" for n in product_names],
            "expert_advice": "ok",
            "missing_essential_steps": [],
        }

    monkeypatch.setattr(ai_service, "generate_routine_from_owned_products", fake_gen)
    monkeypatch.setattr("main.generate_routine_from_owned_products", fake_gen)

    r = client.post(
        "/routine/from-products",
        headers=auth_header(tok),
        json={"product_ids": [green.scan_id, red.scan_id], "language": "en"},
    )
    assert r.status_code == 200, r.text
    assert captured, "expected a generate call"
    assert all("Harsh" not in n for n in captured[0])
    assert any("Foam" in n or "Cleanser" in n for n in captured[0])


def test_api_generate_with_flag_includes_red_and_caution(client, session, monkeypatch):
    email = "gate-api-gen-true@example.com"
    tok = _paid(client, session, email)
    uid = _user_id(session, email)
    set_tier(session, email=email, tier="vip")
    green = _seed_scan(
        session, uid, label="Foam Cleanser", category="cleansers_removers",
        safety_score=9,
    )
    red = _seed_scan(
        session,
        uid,
        label="Harsh Toner",
        category="toners_mists",
        safety_score=3,
        skin_ok=False,
        harmful=RED_FLAGS,
    )

    def fake_gen(skin_type, product_names, language="ar", **kwargs):
        return {
            "morning_steps": [f"{n} — use" for n in product_names],
            "night_steps": [f"{n} — use" for n in product_names],
            "expert_advice": "ok",
            "missing_essential_steps": [],
        }

    monkeypatch.setattr(ai_service, "generate_routine_from_owned_products", fake_gen)
    monkeypatch.setattr("main.generate_routine_from_owned_products", fake_gen)

    r = client.post(
        "/routine/from-products",
        headers=auth_header(tok),
        json={
            "product_ids": [green.scan_id, red.scan_id],
            "language": "en",
            "include_all_scans": True,
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    steps = " ".join(
        list(body.get("morning_steps") or []) + list(body.get("night_steps") or [])
    )
    assert "Harsh" in steps
    assert "ingredient of concern" in steps.lower() or "patch-test" in steps.lower()
