"""PROMPT 50D — web_search label requires real Gemini grounding chunks.

Trace finding: a JSON-only search prompt makes Gemini skip Google Search
(0 grounding chunks) and answer from memory — including invented lists for
unknown products. The grounded step must use a plain question; extraction
then runs on the grounded text only, and every token must appear in it.
"""

from __future__ import annotations

from types import SimpleNamespace

from lib.services import ingredient_lookup_service as ils

_GROUNDED_TEXT = (
    "The full ingredient list published on the brand site:\n"
    "Aqua, Glycerin, Niacinamide, Hyaluronic Acid, Panthenol, Tocopherol, "
    "Allantoin, Sodium PCA\n"
)


class _FakeResp:
    def __init__(self, text: str, chunks=None):
        self.text = text
        if chunks is None:
            self.candidates = [SimpleNamespace(grounding_metadata=None)]
        else:
            self.candidates = [
                SimpleNamespace(
                    grounding_metadata=SimpleNamespace(grounding_chunks=chunks)
                )
            ]


def _chunk(uri: str, title: str):
    return SimpleNamespace(web=SimpleNamespace(uri=uri, title=title))


def _extract_json(ings: str) -> str:
    return f'{{"found": true, "product_name": "Serum", "ingredients": "{ings}"}}'


def _router(grounded_resp, extract_text: str | None = None, calls=None):
    """First call (with google_search tool) → grounded; second → extraction."""

    def _fake(**kwargs):
        cfg = kwargs.get("config")
        tools = getattr(cfg, "tools", None) or []
        if calls is not None:
            calls.append({"tools": bool(tools), "contents": kwargs.get("contents")})
        if tools:
            return grounded_resp
        return _FakeResp(extract_text or "")

    return _fake


def test_web_search_rejects_model_url_without_grounding_chunks(monkeypatch):
    """Bug: previously accepted ingredients_source=web_search on model JSON URL alone."""
    ings = "Aqua, Glycerin, Niacinamide, Hyaluronic Acid, Panthenol"
    monkeypatch.setattr(
        ils,
        "_generate_with_retries",
        _router(_FakeResp(_GROUNDED_TEXT, chunks=None), _extract_json(ings)),
    )
    assert ils.lookup_via_web_search("Serum", "BrandX") is None


def test_web_search_empty_chunks_list_rejected(monkeypatch):
    ings = "Aqua, Glycerin, Niacinamide, Hyaluronic Acid, Panthenol"
    monkeypatch.setattr(
        ils,
        "_generate_with_retries",
        _router(_FakeResp(_GROUNDED_TEXT, chunks=[]), _extract_json(ings)),
    )
    assert ils.lookup_via_web_search("Serum", "BrandX") is None


def test_web_search_accepts_when_raw_response_has_grounding_chunk(monkeypatch):
    ings = (
        "Aqua, Glycerin, Niacinamide, Hyaluronic Acid, Panthenol, Tocopherol, "
        "Allantoin, Sodium PCA"
    )
    chunk = _chunk("https://www.sephora.com/product/x", "sephora.com")
    monkeypatch.setattr(
        ils,
        "_generate_with_retries",
        _router(_FakeResp(_GROUNDED_TEXT, chunks=[chunk]), _extract_json(ings)),
    )
    result = ils.lookup_via_web_search("Serum", "BrandX")
    assert result is not None
    assert result.source == "web_search"
    assert result.grounding_host == "sephora.com"
    assert len([p for p in result.ingredients_text.split(",") if p.strip()]) == 8


def test_grounded_step_uses_plain_question_not_json_only(monkeypatch):
    """JSON-only prompts suppress Google Search grounding (live trace: 0 chunks)."""
    calls: list[dict] = []
    chunk = _chunk("https://cerave.com/x", "cerave.com")
    ings = "Aqua, Glycerin, Niacinamide, Hyaluronic Acid, Panthenol"
    monkeypatch.setattr(
        ils,
        "_generate_with_retries",
        _router(_FakeResp(_GROUNDED_TEXT, chunks=[chunk]), _extract_json(ings), calls),
    )
    ils.lookup_via_web_search("Hydrating Cleanser", "CeraVe")
    grounded = [c for c in calls if c["tools"]]
    assert grounded, "grounded search call missing"
    prompt = str(grounded[0]["contents"])
    assert "Return ONLY valid JSON" not in prompt
    assert "JSON" not in prompt


def test_redirect_uri_host_comes_from_chunk_title(monkeypatch):
    """Gemini chunk URIs are vertexaisearch redirects; real site is web.title."""
    redirect = (
        "https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQ"
    )
    chunk = _chunk(redirect, "cerave.eg")
    ings = (
        "Aqua, Glycerin, Niacinamide, Hyaluronic Acid, Panthenol, Tocopherol, "
        "Allantoin, Sodium PCA"
    )
    monkeypatch.setattr(
        ils,
        "_generate_with_retries",
        _router(_FakeResp(_GROUNDED_TEXT, chunks=[chunk]), _extract_json(ings)),
    )
    dbg: dict = {}
    result = ils.lookup_via_web_search("Serum", "BrandX", debug_out=dbg)
    assert result is not None
    assert result.grounding_host == "cerave.eg"
    assert dbg["grounding_hosts"] == ["cerave.eg"]


def test_extracted_tokens_not_in_grounded_text_are_dropped(monkeypatch):
    """Never invent: extraction may only keep ingredients present in grounded text."""
    chunk = _chunk("https://brand.com/x", "brand.com")
    ings = (
        "Aqua, Glycerin, Niacinamide, Hyaluronic Acid, Panthenol, Tocopherol, "
        "Allantoin, Sodium PCA, Mercury, Hydroquinone"
    )
    monkeypatch.setattr(
        ils,
        "_generate_with_retries",
        _router(_FakeResp(_GROUNDED_TEXT, chunks=[chunk]), _extract_json(ings)),
    )
    result = ils.lookup_via_web_search("Serum", "BrandX")
    assert result is not None
    low = result.ingredients_text.lower()
    assert "mercury" not in low
    assert "hydroquinone" not in low
    assert len([p for p in result.ingredients_text.split(",") if p.strip()]) == 8


def test_grounded_text_without_list_is_miss(monkeypatch):
    """Retailer pages with only 'key ingredients' prose → no web_search list."""
    chunk = _chunk("https://noon.com/x", "noon.com")
    text = "A full official INCI list is not published; key actives include salicylic acid."
    monkeypatch.setattr(
        ils,
        "_generate_with_retries",
        _router(
            _FakeResp(text, chunks=[chunk]),
            '{"found": false, "product_name": "", "ingredients": ""}',
        ),
    )
    dbg: dict = {}
    assert ils.lookup_via_web_search("Shampoo", "Tersus", debug_out=dbg) is None
    assert dbg["grounding_chunk_count"] == 1
    assert dbg["rejected"] in {"found_false", "weak_list", "empty_ingredients"}
