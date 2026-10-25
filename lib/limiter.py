"""Shared SlowAPI limiter (avoid circular imports with route modules)."""

from __future__ import annotations

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address


def client_ip_key(request: Request) -> str:
    """Real client IP behind Railway's single reverse-proxy hop.

    Railway terminates TLS and proxies every request through exactly one
    hop before it reaches this container. That hop appends the real client
    IP as the LAST entry of X-Forwarded-For; anything a caller sent in that
    header themselves is only ever prepended, never trusted. Taking the
    first entry (the old behavior) let a client forge its own IP for rate
    limiting — e.g. a different fake first IP per request would spread
    requests across unlimited buckets and defeat the limiter entirely, or
    (if the proxy ever drops the header) every real user would collapse
    onto the proxy's own address and share one bucket. Taking the LAST
    entry is correct for exactly one trusted hop.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
        if hops:
            return hops[-1]
    return get_remote_address(request)


def user_or_ip_key(request: Request) -> str:
    """Authenticated user id when a valid Bearer token is present, else IP.

    A JWT cannot be produced without the server's secret key, so once a
    request carries one, keying on user_id is strictly more accurate than
    IP: it gives every account its own bucket regardless of shared/NAT'd
    IPs (offices, carrier NAT, VPNs), and an attacker can't buy extra
    buckets just by rotating source IPs or spoofing X-Forwarded-For. Falls
    back to ``client_ip_key`` for logged-out endpoints (e.g. /login) or an
    invalid/expired token, so those keep today's IP-based behavior.
    """
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
        if token:
            try:
                from security import decode_access_token_user_id

                return f"user:{decode_access_token_user_id(token)}"
            except Exception:
                pass
    return f"ip:{client_ip_key(request)}"


limiter = Limiter(key_func=client_ip_key)
