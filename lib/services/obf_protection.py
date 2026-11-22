"""SCAN-1 FINISH E — OBF client guards (timeout, negative cache, breaker, single-flight)."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

import httpx

logger = logging.getLogger(__name__)

OBF_TIMEOUT_SECONDS = 3.0
NEGATIVE_CACHE_TTL_SECONDS = 24 * 3600
CIRCUIT_FAILURE_THRESHOLD = 5
CIRCUIT_WINDOW_SECONDS = 60.0
CIRCUIT_OPEN_SECONDS = 60.0

_negative_cache: dict[str, dict[str, float]] = {}
_failure_times: list[float] = []
_circuit_opened_at: float | None = None
_key_locks: dict[str, threading.Lock] = {}
_meta_lock = threading.Lock()


class ObfTimeoutError(TimeoutError):
    """OBF hard timeout (3s)."""


def _monotonic() -> float:
    return time.monotonic()


def _wall_time() -> float:
    return time.time()


def reset_for_tests() -> None:
    global _circuit_opened_at
    with _meta_lock:
        _negative_cache.clear()
        _failure_times.clear()
        _circuit_opened_at = None
        _key_locks.clear()


def circuit_is_open() -> bool:
    now = _monotonic()
    with _meta_lock:
        if _circuit_opened_at is None:
            return False
        if now - _circuit_opened_at >= CIRCUIT_OPEN_SECONDS:
            return False
        return True


def _record_failure() -> None:
    global _circuit_opened_at
    now = _monotonic()
    with _meta_lock:
        _failure_times.append(now)
        cutoff = now - CIRCUIT_WINDOW_SECONDS
        while _failure_times and _failure_times[0] < cutoff:
            _failure_times.pop(0)
        if len(_failure_times) >= CIRCUIT_FAILURE_THRESHOLD:
            _circuit_opened_at = now
            logger.warning("obf circuit opened for %.0fs", CIRCUIT_OPEN_SECONDS)


def _record_success() -> None:
    global _circuit_opened_at
    with _meta_lock:
        _failure_times.clear()
        _circuit_opened_at = None


def _neg_get(key: str) -> bool:
    now = _wall_time()
    with _meta_lock:
        row = _negative_cache.get(key)
        if not row:
            return False
        if row["expires_at"] <= now:
            _negative_cache.pop(key, None)
            return False
        return True


def _neg_set(key: str) -> None:
    with _meta_lock:
        _negative_cache[key] = {
            "expires_at": _wall_time() + NEGATIVE_CACHE_TTL_SECONDS,
        }


def _lock_for(key: str) -> threading.Lock:
    with _meta_lock:
        lk = _key_locks.get(key)
        if lk is None:
            lk = threading.Lock()
            _key_locks[key] = lk
        return lk


def normalize_obf_key(product_name: str, brand: str = "") -> str:
    return " ".join(
        part.strip().lower()
        for part in ((brand or ""), (product_name or ""))
        if part and part.strip()
    )


def _http_get_json(
    url: str,
    *,
    params: dict[str, Any],
    headers: dict[str, str],
    timeout: float = OBF_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    with httpx.Client(timeout=timeout) as client:
        resp = client.get(url, params=params, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, dict):
            return {}
        return data


def fetch_obf_search(
    *,
    url: str,
    params: dict[str, Any],
    headers: dict[str, str],
    cache_key: str,
) -> dict[str, Any] | None:
    """Return OBF JSON or None on miss/timeout/open circuit. Never caches hits."""
    if not cache_key:
        return None

    lk = _lock_for(cache_key)
    with lk:
        if circuit_is_open():
            return None
        if _neg_get(cache_key):
            return None
        try:
            result = _http_get_json(
                url, params=params, headers=headers, timeout=OBF_TIMEOUT_SECONDS
            )
            _record_success()
        except Exception as exc:
            _record_failure()
            if isinstance(exc, (httpx.TimeoutException, TimeoutError, ObfTimeoutError)):
                logger.warning("OBF timeout: %s", type(exc).__name__)
            else:
                logger.warning("OBF lookup failed: %s", exc)
            _neg_set(cache_key)
            return None
        products = result.get("products") if isinstance(result, dict) else None
        if not products:
            _neg_set(cache_key)
            return None
        return result


def guarded_lookup(
    *,
    product_name: str,
    brand: str,
    url: str,
    params: dict[str, Any],
    headers: dict[str, str],
    parse: Callable[[dict[str, Any]], Any],
) -> Any | None:
    key = normalize_obf_key(product_name, brand)
    payload = fetch_obf_search(
        url=url, params=params, headers=headers, cache_key=key
    )
    if not payload:
        return None
    return parse(payload)
