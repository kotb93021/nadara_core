"""SCAN-1 PATCH — client responses never expose ingredient provenance.

Omar: provenance (source_type / source_url / status / confirmations /
ingredients_source / from_web / grounding_host / lookup_notice) stays
INTERNAL ONLY (DB / scan_events). A web_validated result is a NORMAL report.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from main import ScanAnalyzeResponse
from tests.helpers import (
    auth_header,
    create_profile,
    login_user,
    register_user,
    set_tier,
)

ROOT = Path(__file__).resolve().parents[1]

# Client-facing provenance keys that must never appear on scan analyze / history.
_FORBIDDEN_RESPONSE_KEYS = frozenset(
    {
        "from_web",
        "ingredients_source",
        "ingredients_source_label",
        "lookup_notice",
        "grounding_host",
        "source_type",
        "source_url",
        "confirmations",
    }
)

# User-facing copy that claims ingredients came from the web / an online source.
_WEB_PROVENANCE_COPY = re.compile(
    r"looked up from|from the product name, not read|"
    r"online source|from the web|from an online|"
    r"اتجهت من اسم المنتج|من النت|من الإنترنت|مصدر أونلاين|من مصدر إلكتروني",
    re.IGNORECASE,
)


def test_scan_analyze_response_model_has_no_provenance_fields():
    fields = set(ScanAnalyzeResponse.model_fields)
    leaked = fields & _FORBIDDEN_RESPONSE_KEYS
    assert leaked == set(), f"client model still exposes {sorted(leaked)}"


def test_no_user_facing_web_provenance_strings_in_server_copy():
    """AR/EN resource strings must not say ingredients came from the web."""
    hits: list[str] = []
    for path in [
        ROOT / "main.py",
        *sorted((ROOT / "lib" / "services").glob("*.py")),
    ]:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                text = node.value
                if _WEB_PROVENANCE_COPY.search(text):
                    hits.append(f"{path.name}:{node.lineno}: {text[:120]!r}")
    assert hits == [], "\n".join(hits)


@pytest.mark.parametrize(
    "fixture_name",
    [
        "product_scan_result_normal_en.json",
        "product_scan_result_normal_ar.json",
        "product_scan_result_normal_gated_en.json",
    ],
)
def test_contract_fixtures_have_no_provenance_keys(fixture_name):
    import json

    path = ROOT / "tests" / "fixtures" / "contract" / fixture_name
    data = json.loads(path.read_text(encoding="utf-8"))
    leaked = set(data) & _FORBIDDEN_RESPONSE_KEYS
    assert leaked == set(), f"{fixture_name} still has {sorted(leaked)}"


def test_web_validated_analyze_is_normal_report_without_provenance(
    client, session, monkeypatch
):
    """web_search + grounding → scored normal report; no provenance keys."""
    from types import SimpleNamespace

    import ai_service
    import main as main_mod
    from lib.services.ingredient_lookup_service import IngredientLookupResult

    email = "scan1.web.normal@example.com"
    register_user(client, email=email, full_name="Web Normal")
    set_tier(session, email=email, tier="vip")
    token = login_user(client, email=email)
    create_profile(client, token)

    monkeypatch.setattr(
        "main.extract_package_from_image",
        lambda *_a, **_k: SimpleNamespace(
            ingredients_text="",
            product_name="Soft Cream",
            brand="Acme",
            image_unclear=False,
        ),
    )
    monkeypatch.setattr(
        "main.resolve_ingredients_by_product_identity",
        lambda *_a, **_k: IngredientLookupResult(
            ingredients_text=(
                "Aqua, Glycerin, Ceramide NP, Dimethicone, Sodium Hyaluronate, "
                "Phenoxyethanol, Carbomer, Tocopherol, Panthenol, Niacinamide, "
                "Cetyl Alcohol, Stearic Acid, Xanthan Gum"
            ),
            source="web_search",
            source_label="web",
            source_url="https://www.sephora.com/product/x",
            grounding_host="www.sephora.com",
        ),
    )
    monkeypatch.setattr(
        ai_service,
        "analyze_ingredients",
        lambda *_a, **_k: {
            "safety_score": 8,
            "skin_type_compatibility": True,
            "harmful_ingredients": [],
            "medical_verdict": "",
            "natural_tip": "",
            "personal_note": "",
            "recommended_alternatives": [],
            "product_category": "moisturizer",
        },
    )

    r = client.post(
        "/scan/analyze",
        headers=auth_header(token),
        data={"language": "en"},
        files={"image": ("x.jpg", b"fake-bytes", "image/jpeg")},
    )
    assert r.status_code in {200, 201}, r.text
    body = r.json()
    leaked = set(body) & _FORBIDDEN_RESPONSE_KEYS
    assert leaked == set(), f"response leaked {sorted(leaked)}"
    # Normal scored report — not identity_only / no-verdict.
    assert int(body.get("safety_score") or 0) >= 7
    assert body.get("lookup_notice") in (None, "")
    assert "ingredients_source" not in body
