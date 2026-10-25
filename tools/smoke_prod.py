"""Production smoke checks for nadara_core (read-only; never prints secrets).

Usage:
  python tools/smoke_prod.py https://<base-url>

Optional authenticated checks (no chat send / no quota burn):
  set SMOKE_EMAIL and SMOKE_PASSWORD in the environment (values never echoed).

TLS trust store:
  This script prefers your OS's own certificate trust store (via the
  `truststore` package) over Python's bundled `certifi` list, which matches
  what a browser / most other OS tools trust and avoids false "cert not
  trusted" failures behind corporate proxies or custom root CAs.
    Install it with:  pip install truststore
  If `truststore` isn't installed, this script silently falls back to
  Python's default TLS verification — still safe, just using certifi's CA
  bundle instead of the OS trust store.

Exit code 0 if all checks PASS; 1 if any FAIL.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

try:
    import truststore

    truststore.inject_into_ssl()
except ImportError:
    pass  # fall back to Python's default (certifi) TLS verification

# Some Windows consoles default stdout to a legacy codepage (e.g. cp1252)
# that can't encode the arrows used in PASS/FAIL messages below; force
# UTF-8 so the script never crashes mid-run over a cosmetic character.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def _req(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
    timeout: float = 20.0,
) -> tuple[int, str]:
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return int(resp.status), raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        return int(exc.code), raw
    except Exception as exc:
        # Connection-level failure (DNS, TLS, timeout, refused, etc). Report
        # only the exception class + message — never the request headers or
        # any token, which this function never includes in `exc` anyway
        # since urllib exceptions don't echo request headers.
        return 0, f"{type(exc).__name__}: {exc}"


def _pass(name: str) -> None:
    print(f"PASS  {name}")


def _fail(name: str, detail: str = "") -> None:
    suffix = f" — {detail}" if detail else ""
    print(f"FAIL  {name}{suffix}")


def _status_detail(code: int, body: str) -> str:
    """Failure detail string: on a connection error (code 0) this surfaces
    the exception class + message captured by `_req` (no headers/tokens);
    otherwise just the HTTP status code."""
    if code == 0:
        return body
    return f"status={code}"


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python tools/smoke_prod.py https://<base-url>")
        return 1

    base = sys.argv[1].rstrip("/")
    failed = 0

    # --- Unauthenticated ---
    code, body = _req("GET", f"{base}/health")
    if code == 200 and "ok" in body.lower():
        _pass("GET /health")
    else:
        _fail("GET /health", _status_detail(code, body))
        failed += 1

    code, body = _req("GET", f"{base}/")
    if code == 200:
        _pass("GET /")
    else:
        _fail("GET /", _status_detail(code, body))
        failed += 1

    code, body = _req("GET", f"{base}/delete-account")
    if code == 200 and ("html" in body.lower() or "<" in body):
        _pass("GET /delete-account (HTML)")
    else:
        _fail("GET /delete-account", _status_detail(code, body))
        failed += 1

    code, body = _req("GET", f"{base}/api/v1/chat/status")
    if code in {401, 403}:
        _pass("GET /api/v1/chat/status without token → 401/403")
    else:
        _fail("GET /api/v1/chat/status without token", _status_detail(code, body))
        failed += 1

    code, body = _req(
        "POST",
        f"{base}/api/v1/chat/messages",
        body={"message": "hi", "language": "ar", "source": "home"},
    )
    if code in {401, 403}:
        _pass("POST /api/v1/chat/messages without token → 401/403")
    else:
        _fail(
            "POST /api/v1/chat/messages without token", _status_detail(code, body)
        )
        failed += 1

    code, body = _req(
        "DELETE",
        f"{base}/api/v1/account",
        body={"password": "x", "confirm": True},
    )
    if code in {401, 403}:
        _pass("DELETE /api/v1/account without token → 401/403")
    else:
        _fail("DELETE /api/v1/account without token", _status_detail(code, body))
        failed += 1

    # Points / rewards endpoints must also 401/403 without a token — these
    # are new in the points-ledger launch and are easy to forget to guard.
    code, body = _req("GET", f"{base}/api/v1/points/balance")
    if code in {401, 403}:
        _pass("GET /api/v1/points/balance without token → 401/403")
    else:
        _fail(
            "GET /api/v1/points/balance without token", _status_detail(code, body)
        )
        failed += 1

    code, body = _req("GET", f"{base}/api/v1/rewards")
    if code in {401, 403}:
        _pass("GET /api/v1/rewards without token → 401/403")
    else:
        _fail("GET /api/v1/rewards without token", _status_detail(code, body))
        failed += 1

    code, body = _req(
        "POST",
        f"{base}/api/v1/points/events",
        body={"event_type": "app_open"},
    )
    if code in {401, 403}:
        _pass("POST /api/v1/points/events without token → 401/403")
    else:
        _fail(
            "POST /api/v1/points/events without token", _status_detail(code, body)
        )
        failed += 1

    # Privacy page — optional (PASS if present, SKIP if missing).
    privacy_paths = ("/privacy", "/privacy-policy", "/legal/privacy")
    privacy_hit = False
    for path in privacy_paths:
        code, body = _req("GET", f"{base}{path}")
        if code == 200 and body.strip():
            _pass(f"GET {path}")
            privacy_hit = True
            break
    if not privacy_hit:
        print("SKIP  privacy policy page (not found on this service)")

    # --- Optional authenticated (no chat send) ---
    email = (os.environ.get("SMOKE_EMAIL") or "").strip()
    password = (os.environ.get("SMOKE_PASSWORD") or "").strip()
    if not email or not password:
        print("SKIP  authenticated checks (SMOKE_EMAIL / SMOKE_PASSWORD not set)")
    else:
        code, body = _req(
            "POST",
            f"{base}/login",
            body={"email": email, "password": password},
        )
        token = ""
        if code == 200:
            try:
                token = str(json.loads(body).get("access_token") or "")
            except Exception:
                token = ""
        if code == 200 and token:
            _pass("POST /login")
        else:
            _fail("POST /login", _status_detail(code, body))
            failed += 1
            token = ""

        if token:
            auth = {"Authorization": f"Bearer {token}"}
            code, body = _req("GET", f"{base}/api/v1/chat/status", headers=auth)
            if code == 200:
                try:
                    data = json.loads(body)
                except Exception:
                    data = {}
                has_fields = all(
                    k in data for k in ("daily_limit", "remaining", "resets_at")
                )
                if has_fields:
                    _pass("GET /api/v1/chat/status (tier/quota fields present)")
                else:
                    _fail("GET /api/v1/chat/status", "missing quota fields")
                    failed += 1
            else:
                _fail("GET /api/v1/chat/status", _status_detail(code, body))
                failed += 1

            code, body = _req(
                "GET", f"{base}/api/v1/chat/history", headers=auth
            )
            if code == 200:
                _pass("GET /api/v1/chat/history")
            else:
                _fail("GET /api/v1/chat/history", _status_detail(code, body))
                failed += 1

    print("-" * 40)
    if failed:
        print(f"RESULT  {failed} failed")
        return 1
    print("RESULT  all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
