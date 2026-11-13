"""PROMPT 54 Step 8 — the server never presents Ciloria as a professional.

Scans every place server text can come from:
1) all non-docstring string literals in ai_service.py, main.py, lib/services/*.py
   (prompts, ban lines, fallbacks, user copy);
2) the real prompts built for daily tip / routine / routine-from-products;
3) pydantic schema field descriptions (Gemini response schemas + API models);
4) the OpenAPI document (title, description, route + parameter descriptions);
5) committed contract fixtures and the mocked model outputs in tests.

A profession word is allowed only when the surrounding text matches an
allowlist entry, each with a reason (referrals, ban rules, detectors, brand,
field identifiers).
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

import ai_service

ROOT = Path(__file__).resolve().parents[1]

PROFESSION_WORD = re.compile(
    r"pharmac\w*|dermatolog\w*|doctor\w*|physician\w*|\bnurse\w*|\bexpert\w*|"
    r"صيدل\S*|طبيب\S*|دكتور\S*|أخصائي\S*|اخصائي\S*",
    re.IGNORECASE,
)

# (pattern, reason) — matched against the text around the hit.
ALLOWLIST: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"never (?:say or imply|claim)|claim any medical or pharmacy profession|"
            r"never claim to be|not a substitute|مش بديل|ever claim",
            re.IGNORECASE,
        ),
        "rule or disclaimer that forbids the claim",
    ),
    (re.compile(r"\(\?:|\\b|\[\\s"), "detector regex source, not user text"),
    (
        re.compile(
            r"see a dermatologist|need a dermatologist|ask your doctor|"
            r"doctor or (?:a )?pharmacist should decide|doctor/pharmacist should decide|"
            r"dermatologist / doctor|dermatologist's advice|doctor disclaimer|"
            r"اسألي دكتور\S*|اسألي أخصائيت\S*|اسألي الصيدلي|طبيبة جلدية|دكتور جلدية|"
            r"دكتور الجلدية|الدكتور أو الصيدلي|من الدكتور|"
            r"referring to a professional|pharmacist/dermatologist|"
            r"parent/doctor guide|الأهل/الطبيبة",
            re.IGNORECASE,
        ),
        "referral to a real professional",
    ),
    (
        re.compile(r"^(?:Expert Advice|Reviewed By Expert)$"),
        "OpenAPI title auto-generated from a contract field name",
    ),
    (re.compile(r"دكتور جارت|dr\.? ?jart|pharmaceris", re.IGNORECASE), "brand name"),
    (
        re.compile(
            r"expert_advice|expert_gated|EXPERT_GATED|reviewed_by_expert|"
            r"EXPERT_REVIEW|expert-review|non-experts",
            re.IGNORECASE,
        ),
        "field / flag / doc identifier, or audience wording",
    ),
)

# Exact persona phrasings that must never come back.
PERSONA_CLAIMS = re.compile(
    r"you are[^.\n]{0,60}(?:pharmacist|doctor|dermatologist|physician|expert)|"
    r"thinks like a careful pharmacist|pharmacy expert|expert pharmacy|"
    r"pharmacy tip|dermatology pharmacist|صيدلي البشرة",
    re.IGNORECASE,
)


def _offenders(text: str, *, where: str) -> list[str]:
    """Check line by line: one prompt rule / one copy line per line."""
    hits: list[str] = []
    ban_rule = ALLOWLIST[0][0]
    for line in text.split("\n"):
        persona = PERSONA_CLAIMS.search(line)
        if persona and not ban_rule.search(line):
            hits.append(f"{where}: persona claim: {persona.group(0)!r}")
            continue
        if not PROFESSION_WORD.search(line):
            continue
        if any(p.search(line) for p, _reason in ALLOWLIST):
            continue
        hits.append(f"{where}: {line.strip()[:200]!r}")
    return hits


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            body = getattr(node, "body", None) or []
            if body and isinstance(body[0], ast.Expr) and isinstance(
                getattr(body[0], "value", None), ast.Constant
            ):
                ids.add(id(body[0].value))
    return ids


def _string_literals(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    docs = _docstring_nodes(tree)
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in docs:
                continue
            out.append((node.lineno, node.value))
    return out


def _server_source_files() -> list[Path]:
    files = [ROOT / "ai_service.py", ROOT / "main.py"]
    files += sorted((ROOT / "lib" / "services").glob("*.py"))
    return files


def test_server_string_literals_have_no_profession_claims():
    hits: list[str] = []
    for path in _server_source_files():
        for lineno, text in _string_literals(path):
            hits += _offenders(text, where=f"{path.name}:{lineno}")
    assert hits == [], "\n".join(hits)


def _capture_prompts(monkeypatch) -> list[str]:
    captured: list[str] = []

    def fake_generate(*, operation, model, contents, config=None):
        captured.append(str(contents))
        if operation == "daily_tip":
            return SimpleNamespace(
                parsed=ai_service.DailyTipResult(tip="Drink water."), text=""
            )
        if operation == "routine_generate":
            return SimpleNamespace(
                parsed=ai_service.SkinRoutineResult(
                    morning_steps=["a"], night_steps=["b"], expert_advice="x"
                ),
                text="",
            )
        return SimpleNamespace(
            parsed=ai_service.SkinRoutineFromProductsResult(
                morning_steps=["Gentle Cleanser"],
                night_steps=["Light Moisturizer"],
                expert_advice="x",
                missing_essential_steps=[],
            ),
            text="",
        )

    monkeypatch.setattr(ai_service, "_generate_content_logged", fake_generate)
    for cache_name in ("daily_tip_cache", "skin_routine_cache"):
        cache = getattr(ai_service, cache_name, None)
        if cache is not None and hasattr(cache, "get"):
            monkeypatch.setattr(cache, "get", lambda *_a, **_k: None)
    for lang, country in (("ar", "EG"), ("ar", "SA"), ("en", "EG")):
        try:
            ai_service.generate_daily_tip(
                "oily", "follicular", language=lang, country_code=country
            )
        except Exception:
            pass
        try:
            ai_service.generate_skin_routine(
                "oily", "acne", language=lang, country_code=country
            )
        except Exception:
            pass
        try:
            ai_service.generate_routine_from_owned_products(
                "oily",
                ["Gentle Cleanser", "Light Moisturizer"],
                language=lang,
                country_code=country,
            )
        except Exception:
            pass
    return captured


def test_built_prompts_use_neutral_persona_and_ban_line(monkeypatch):
    prompts = _capture_prompts(monkeypatch)
    assert len(prompts) >= 9, len(prompts)
    hits: list[str] = []
    for i, prompt in enumerate(prompts):
        hits += _offenders(prompt, where=f"prompt#{i}")
    assert hits == [], "\n".join(hits)
    for prompt in prompts:
        assert "a friendly skincare assistant" in prompt, prompt[:200]
        assert re.search(
            r"never claim to be a pharmacist, doctor, dermatologist",
            prompt,
            re.IGNORECASE,
        ), prompt[:200]


def _all_models(module) -> list[type[BaseModel]]:
    out = []
    for value in vars(module).values():
        if (
            isinstance(value, type)
            and issubclass(value, BaseModel)
            and value is not BaseModel
            and value.__module__ == module.__name__
        ):
            out.append(value)
    return out


def test_schema_descriptions_have_no_profession_claims():
    import main

    hits: list[str] = []
    for module in (ai_service, main):
        for model in _all_models(module):
            for name, field in model.model_fields.items():
                hits += _offenders(
                    field.description or "",
                    where=f"{module.__name__}.{model.__name__}.{name}",
                )
    assert hits == [], "\n".join(hits)


def _walk_strings(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk_strings(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk_strings(v, f"{path}[{i}]")
    elif isinstance(obj, str):
        yield path, obj


def test_openapi_title_and_descriptions_have_no_profession_claims():
    import main

    doc = main.app.openapi()
    hits: list[str] = []
    hits += _offenders(main.app.title, where="app.title")
    hits += _offenders(main.app.description or "", where="app.description")
    for path, text in _walk_strings(doc):
        if path.endswith((".description", ".summary", ".title")):
            hits += _offenders(text, where=f"openapi{path}")
    assert hits == [], "\n".join(hits)


def test_contract_fixtures_and_mocked_outputs_have_no_profession_claims():
    hits: list[str] = []
    fixture_dir = ROOT / "tests" / "fixtures" / "contract"
    for path in sorted(fixture_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        for where, text in _walk_strings(payload):
            hits += _offenders(text, where=f"{path.name}{where}")
    for name in ("conftest.py", "test_prompt46_contract_fixtures.py"):
        for lineno, text in _string_literals(ROOT / "tests" / name):
            hits += _offenders(text, where=f"tests/{name}:{lineno}")
    assert hits == [], "\n".join(hits)


@pytest.mark.parametrize(
    "text",
    [
        'You are "Ciloria", an expert dermatology pharmacist.',
        "like a smart bestie who also thinks like a careful pharmacist.",
        "Nadara Core | صيدلي البشرة الذكي",
        "General expert pharmacy advice",
        "أنا دكتورة وهقولك",
    ],
)
def test_guard_catches_known_claims(text):
    assert _offenders(text, where="probe")


@pytest.mark.parametrize(
    "text",
    [
        "If irritation continues, see a dermatologist.",
        "اسألي دكتورتك قبل الاستخدام.",
        "منتجات دكتور جارت",
        "expert_advice",
        "Never claim to be a pharmacist, doctor, dermatologist or any professional.",
    ],
)
def test_guard_allows_referrals_rules_and_brand(text):
    assert _offenders(text, where="probe") == []
