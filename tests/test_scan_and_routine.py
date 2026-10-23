"""Product scan + routine generate + daily checklist completion."""

from __future__ import annotations

from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
)


def _ready_user(client, email: str) -> str:
    register_user(client, email=email)
    token = login_user(client, email=email)
    create_profile(client, token)
    return token


def test_product_scan_analyze_with_ingredients_text(client):
    token = _ready_user(client, "scan.ok@example.com")
    response = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={
            "ingredients_text": "Aqua, Glycerin, Niacinamide, Phenoxyethanol",
            "language": "ar",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["scan_id"] > 0
    assert body["safety_score"] == 8
    assert body["skin_type_compatibility"] is True
    # Free tier: smart_alternatives soft-gated → empty list (not 403).
    assert body["recommended_alternatives"] == []


def test_product_scan_alternatives_for_standard(client, session):
    from tests.helpers import set_tier

    register_user(client, email="scan.alts@example.com")
    set_tier(session, email="scan.alts@example.com", tier="standard")
    token = login_user(client, email="scan.alts@example.com")
    create_profile(client, token)
    response = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={
            "ingredients_text": "Aqua, Glycerin, Niacinamide, Phenoxyethanol",
            "language": "ar",
        },
    )
    assert response.status_code == 201, response.text
    alts = response.json()["recommended_alternatives"]
    assert len(alts) == 3
    for alt in alts:
        assert alt.get("product_name") in ("", None)
        assert alt.get("brand") in ("", None)
        assert alt.get("product_type")
        assert isinstance(alt.get("look_for"), list)
        assert isinstance(alt.get("avoid"), list)
        blob = " ".join(
            [
                str(alt.get("product_type") or ""),
                str(alt.get("texture_price_hint") or ""),
                str(alt.get("reason") or ""),
                *[str(x) for x in (alt.get("look_for") or [])],
                *[str(x) for x in (alt.get("avoid") or [])],
            ]
        ).casefold()
        for brand in ("cerave", "la roche", "ordinary", "bioderma", "ciloria"):
            assert brand not in blob, blob


def test_scan_history_respects_limit(client):
    token = _ready_user(client, "scan.hist@example.com")
    headers = auth_header(token)
    for i in range(3):
        r = client.post(
            "/scan/analyze",
            headers=headers,
            data={
                "ingredients_text": f"Aqua, Ingredient{i}, Glycerin",
                "language": "ar",
            },
        )
        assert r.status_code == 201, r.text

    limited = client.get("/scan/history", headers=headers, params={"limit": 2})
    assert limited.status_code == 200
    assert len(limited.json()) == 2

    all_rows = client.get("/scan/history", headers=headers, params={"limit": 50})
    assert all_rows.status_code == 200
    assert len(all_rows.json()) == 3


def test_routine_generate_returns_steps_and_phase(client):
    token = _ready_user(client, "routine.gen@example.com")
    response = client.post(
        "/routine/generate",
        headers=auth_header(token),
        json={"skin_concern": "acne", "language": "ar"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["morning_steps"]) >= 1
    assert len(body["night_steps"]) >= 1
    assert body["expert_advice"]
    assert body["cycle_phase"] in {
        "menstrual",
        "follicular",
        "ovulation",
        "luteal",
        "normal",
    }


def test_routine_daily_completion_checklist(client):
    token = _ready_user(client, "routine.check@example.com")
    headers = auth_header(token)
    day = "2026-10-22"

    empty = client.get(
        "/routine/daily-completion",
        headers=headers,
        params={"date": day},
    )
    assert empty.status_code == 200
    assert empty.json()["morning_completed"] is False
    assert empty.json()["evening_completed"] is False

    morning = client.post(
        "/routine/daily-completion",
        headers=headers,
        json={"slot": "morning", "completed": True, "date": day},
    )
    assert morning.status_code == 200
    assert morning.json()["morning_completed"] is True
    assert morning.json()["evening_completed"] is False

    evening = client.post(
        "/routine/daily-completion",
        headers=headers,
        json={"slot": "evening", "completed": True, "date": day},
    )
    assert evening.status_code == 200
    assert evening.json()["morning_completed"] is True
    assert evening.json()["evening_completed"] is True

    again = client.get(
        "/routine/daily-completion",
        headers=headers,
        params={"date": day},
    )
    assert again.status_code == 200
    assert again.json()["morning_completed"] is True
    assert again.json()["evening_completed"] is True
