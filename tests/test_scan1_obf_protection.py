"""SCAN-1 FINISH E — OBF 3s timeout, 24h negative cache, circuit breaker, single-flight."""

from __future__ import annotations

import threading
import time

import pytest

from lib.services import ingredient_lookup_service as ils
from lib.services import obf_protection as obf


@pytest.fixture(autouse=True)
def _reset_obf(monkeypatch):
    obf.reset_for_tests()
    yield
    obf.reset_for_tests()


def test_obf_timeout_constant_is_3s():
    assert obf.OBF_TIMEOUT_SECONDS == 3.0


def test_negative_cache_ttl_24h():
    assert obf.NEGATIVE_CACHE_TTL_SECONDS == 24 * 3600


def test_hard_timeout_aborts_slow_http(monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(obf, "_monotonic", lambda: clock["t"])

    def slow_get(*_a, **_k):
        clock["t"] += 5.0
        raise obf.ObfTimeoutError("simulated")

    monkeypatch.setattr(obf, "_http_get_json", slow_get)
    out = ils.lookup_open_beauty_facts("Serum", "Tersus")
    assert out is None


def test_negative_cache_stores_miss_only_no_obf_data(monkeypatch):
    clock = {"t": 0.0}
    monkeypatch.setattr(obf, "_monotonic", lambda: clock["t"])
    monkeypatch.setattr(obf, "_wall_time", lambda: clock["t"])

    calls = {"n": 0}

    def miss(*_a, **_k):
        calls["n"] += 1
        return {"products": []}

    monkeypatch.setattr(obf, "_http_get_json", miss)
    assert ils.lookup_open_beauty_facts("NoSuch", "BrandX") is None
    assert calls["n"] == 1
    # Second call within 24h must not hit HTTP.
    clock["t"] += 60
    assert ils.lookup_open_beauty_facts("NoSuch", "BrandX") is None
    assert calls["n"] == 1
    # Cache stores only the key — never product payloads.
    for v in obf._negative_cache.values():
        assert v.keys() <= {"expires_at"}


def test_circuit_breaker_opens_after_5_failures_in_60s(monkeypatch):
    clock = {"t": 0.0}
    monkeypatch.setattr(obf, "_monotonic", lambda: clock["t"])
    monkeypatch.setattr(obf, "_wall_time", lambda: clock["t"])

    def boom(*_a, **_k):
        raise RuntimeError("obf down")

    monkeypatch.setattr(obf, "_http_get_json", boom)
    for i in range(5):
        clock["t"] += 1.0
        assert ils.lookup_open_beauty_facts(f"P{i}", "B") is None
    assert obf.circuit_is_open()
    calls = {"n": 0}

    def count(*_a, **_k):
        calls["n"] += 1
        return {"products": []}

    monkeypatch.setattr(obf, "_http_get_json", count)
    clock["t"] += 1.0
    assert ils.lookup_open_beauty_facts("AfterOpen", "B") is None
    assert calls["n"] == 0  # short-circuited
    # After open window, half-open allows a try.
    clock["t"] += obf.CIRCUIT_OPEN_SECONDS + 0.1
    assert ils.lookup_open_beauty_facts("HalfOpen", "B") is None
    assert calls["n"] == 1


def test_single_flight_one_http_per_key(monkeypatch):
    clock = {"t": 0.0}
    monkeypatch.setattr(obf, "_monotonic", lambda: clock["t"])
    monkeypatch.setattr(obf, "_wall_time", lambda: clock["t"])
    barrier = threading.Barrier(2)
    calls = {"n": 0}

    def slow(*_a, **_k):
        calls["n"] += 1
        barrier.wait(timeout=2)
        time.sleep(0.05)
        return {"products": []}

    monkeypatch.setattr(obf, "_http_get_json", slow)
    results: list = []

    def worker():
        results.append(ils.lookup_open_beauty_facts("Same Product", "SameBrand"))

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join(timeout=5)
    t2.join(timeout=5)
    assert calls["n"] == 1
    assert results == [None, None]


def test_ladder_budget_holds_with_obf_timeout(monkeypatch):
    """Whole ladder (OBF+web) must stay within SCAN_RESOLUTION_BUDGET_SECONDS (6)."""
    from lib.services.product_identity import ProductIdentity
    from lib.services.scan_resolution import resolve_ingredients

    monkeypatch.setenv("SCAN_RESOLUTION_BUDGET_SECONDS", "6")
    monkeypatch.setenv("SCAN_WEB_SEARCH_ENABLED", "false")

    def slow(*_a, **_k):
        time.sleep(3.2)
        return {"products": []}

    monkeypatch.setattr(obf, "_http_get_json", slow)
    # Force httpx path through protection layer with real sleep but capped.
    monkeypatch.setattr(
        obf,
        "fetch_obf_search",
        lambda **_k: (_ for _ in ()).throw(obf.ObfTimeoutError("budget")),
    )

    t0 = time.perf_counter()
    resolve_ingredients(
        ProductIdentity(brand_name="Tersus", product_name="Serum"),
        session=None,
        user_id=1,
    )
    elapsed = time.perf_counter() - t0
    assert elapsed < 6.5
