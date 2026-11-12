"""Classify Gemini/Google GenAI errors for scan OCR + analyze (PROMPT 50C)."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


@dataclass(frozen=True)
class GeminiErrorInfo:
    """Normalized upstream error (never includes API keys or user text)."""

    http_status: int | None
    google_status: str  # RESOURCE_EXHAUSTED | PERMISSION_DENIED | ...
    retryable: bool
    message_snip: str  # first ~200 chars, redacted


def _redact(text: str) -> str:
    import re

    out = text or ""
    out = re.sub(r"AIza[0-9A-Za-z_\-]{10,}", "[REDACTED_KEY]", out)
    out = re.sub(r"AQ\.[0-9A-Za-z_\-]{10,}", "[REDACTED_KEY]", out)
    return out


def classify_gemini_error(exc: BaseException) -> GeminiErrorInfo:
    """Map google.genai / httpx / timeout exceptions into a stable shape."""
    http_status: int | None = getattr(exc, "code", None)
    if not isinstance(http_status, int):
        http_status = None
    google_status = str(getattr(exc, "status", "") or "").strip().upper()
    raw = _redact(str(exc))
    snip = raw[:200]

    blob = f"{google_status} {raw}".upper()
    if http_status is None:
        if "429" in blob:
            http_status = 429
        elif "403" in blob:
            http_status = 403
        elif "503" in blob:
            http_status = 503
        elif "401" in blob:
            http_status = 401
        elif "400" in blob:
            http_status = 400

    if not google_status:
        for marker in (
            "RESOURCE_EXHAUSTED",
            "PERMISSION_DENIED",
            "UNAVAILABLE",
            "INVALID_ARGUMENT",
            "DEADLINE_EXCEEDED",
            "UNAUTHENTICATED",
        ):
            if marker in blob:
                google_status = marker
                break
    if not google_status:
        if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
            google_status = "DEADLINE_EXCEEDED"
        else:
            google_status = type(exc).__name__.upper()

    retryable = google_status in {
        "RESOURCE_EXHAUSTED",
        "UNAVAILABLE",
        "DEADLINE_EXCEEDED",
    } or http_status in {429, 503} or isinstance(
        exc, (TimeoutError, asyncio.TimeoutError)
    )
    # Hard auth / invalid key / permission — fail fast, no long retries.
    if google_status in {
        "PERMISSION_DENIED",
        "UNAUTHENTICATED",
        "INVALID_ARGUMENT",
    } or http_status in {400, 401, 403}:
        # INVALID_ARGUMENT for API_KEY_INVALID is not retryable.
        if "API_KEY" in blob or google_status != "INVALID_ARGUMENT":
            retryable = False
        if "API_KEY" in blob:
            retryable = False

    return GeminiErrorInfo(
        http_status=http_status,
        google_status=google_status,
        retryable=retryable,
        message_snip=snip,
    )


async def call_with_gemini_retries(
    factory: Callable[[], Awaitable[T]],
    *,
    remaining_seconds: Callable[[], float],
    max_attempts: int = 3,
    operation: str = "scan_ocr",
) -> T:
    """Retry ONLY retryable Gemini failures, always inside the e2e budget."""
    last_exc: BaseException | None = None
    for attempt in range(max_attempts):
        budget = remaining_seconds()
        if budget <= 1.0:
            break
        try:
            return await asyncio.wait_for(factory(), timeout=budget)
        except asyncio.TimeoutError as exc:
            last_exc = exc
            info = classify_gemini_error(exc)
            logger.warning(
                "scan_gemini_retry op=%s attempt=%s status=%s http=%s retryable=%s",
                operation,
                attempt + 1,
                info.google_status,
                info.http_status,
                info.retryable,
            )
            if attempt >= max_attempts - 1:
                raise
            sleep_s = min(1.5 * (attempt + 1), max(0.5, remaining_seconds() - 1.0))
            await asyncio.sleep(sleep_s)
        except Exception as exc:
            last_exc = exc
            info = classify_gemini_error(exc)
            logger.warning(
                "scan_gemini_retry op=%s attempt=%s status=%s http=%s retryable=%s snip=%s",
                operation,
                attempt + 1,
                info.google_status,
                info.http_status,
                info.retryable,
                info.message_snip[:120],
            )
            if not info.retryable or attempt >= max_attempts - 1:
                raise
            sleep_s = min(1.5 * (attempt + 1), max(0.5, remaining_seconds() - 1.0))
            await asyncio.sleep(sleep_s)
    assert last_exc is not None
    raise last_exc


def sync_call_with_gemini_retries(
    factory: Callable[[], T],
    *,
    deadline_monotonic: float,
    max_attempts: int = 3,
    operation: str = "scan_ocr",
) -> T:
    """Sync variant for thread workers (OCR/analyze)."""
    last_exc: BaseException | None = None
    for attempt in range(max_attempts):
        remaining = deadline_monotonic - time.monotonic()
        if remaining <= 1.0:
            break
        try:
            return factory()
        except Exception as exc:
            last_exc = exc
            info = classify_gemini_error(exc)
            logger.warning(
                "scan_gemini_retry op=%s attempt=%s status=%s http=%s retryable=%s snip=%s",
                operation,
                attempt + 1,
                info.google_status,
                info.http_status,
                info.retryable,
                info.message_snip[:120],
            )
            if not info.retryable or attempt >= max_attempts - 1:
                raise
            sleep_s = min(1.5 * (attempt + 1), max(0.5, remaining - 1.0))
            time.sleep(sleep_s)
    assert last_exc is not None
    raise last_exc
