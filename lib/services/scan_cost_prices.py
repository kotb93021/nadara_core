"""Gemini list prices for scan_events / scan_cost_report (SCAN-1 Part 6).

Re-checked against Google AI Gemini API pricing page on 2026-11-22
(ai.google.dev/gemini-api/docs/pricing). Update this module when rates change.
"""

from __future__ import annotations

# USD per 1M tokens. Source: Google AI Gemini API pricing, 2026-11-22.
# gemini-3.1-flash-lite: $0.25 / 1M input, $1.50 / 1M output (owner-specified;
# page re-check date above — confirm before changing).
PRICES_USD_PER_MTEN: dict[str, tuple[float, float]] = {
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-3.5-flash": (0.50, 3.00),
    "gemini-3.5-flash-lite": (0.30, 2.50),
}

PRICE_SOURCE = "https://ai.google.dev/gemini-api/docs/pricing"
PRICE_CHECKED_ON = "2026-11-22"


def estimate_call_usd(model: str, tokens_in: int, tokens_out: int) -> float:
    inp, out = PRICES_USD_PER_MTEN.get(
        (model or "").strip(),
        PRICES_USD_PER_MTEN["gemini-3.1-flash-lite"],
    )
    return (max(0, tokens_in) / 1_000_000.0) * inp + (
        max(0, tokens_out) / 1_000_000.0
    ) * out
