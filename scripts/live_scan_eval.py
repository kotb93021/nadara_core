"""PROMPT 50C — labeled live scan evaluation against /scan/analyze.

Reads photos from Desktop\\scan_test_photos\\<class>\\ where <class> is one of:
  front | ingredients | arabic | blurry | not_product

Classes (PROMPT 50C):
  front / ingredients / arabic:
    PASS = 2xx report with ingredients (verified or unverified)
    WEAK = identity_only
    FAIL = needs_better_photo / error / hang
  blurry:
    PASS = any report OR clear guidance message
    FAIL = hang / blank / crash
  not_product:
    PASS = structured needs_better_photo guidance (no invented product report)
    FAIL = invented product report

Dev: SCAN_EVAL_DEBUG=1, SCAN_EVAL_FORCE_OBF_MISS=1 (eval only).
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PHOTOS_DIR = Path.home() / "Desktop" / "scan_test_photos"
EXPECTED_CLASSES = (
    "front",
    "ingredients",
    "arabic",
    "blurry",
    "not_product",
)

# ASSUMPTIONS — Gemini Flash-Lite list prices unless verified on Google pricing page.
PRICE_INPUT_PER_M = 0.10
PRICE_OUTPUT_PER_M = 0.40


def _load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    # Prefer python-dotenv, but fall back to manual parse if env was poisoned.
    try:
        from dotenv import load_dotenv

        load_dotenv(dotenv_path=env_path, override=True)
    except Exception:
        pass
    # Ensure key is present even if a 1-char placeholder was in the process env.
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if len(key) < 20:
        for line in env_path.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith("GEMINI_API_KEY="):
                _, v = line.split("=", 1)
                os.environ["GEMINI_API_KEY"] = v.strip().strip('"').strip("'")
                break


def _collect_photos(photos_dir: Path) -> tuple[list[tuple[str, Path]], list[str]]:
    missing: list[str] = []
    pairs: list[tuple[str, Path]] = []
    for cls in EXPECTED_CLASSES:
        folder = photos_dir / cls
        if not folder.is_dir():
            missing.append(cls)
            continue
        for p in sorted(folder.iterdir()):
            if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                pairs.append((cls, p))
    return pairs, missing


def _classify_row(
    expected: str,
    *,
    status: int,
    analysis_source: str | None,
    code: str | None,
    ingredients_n: int,
    verification: str | None,
    elapsed: float,
) -> str:
    src = (analysis_source or "").strip()
    _ = verification
    if expected in {"front", "arabic"}:
        if status < 400 and src in {"ingredients_from_photo", "name_lookup"} and ingredients_n > 0:
            return "PASS"
        if status < 400 and src == "identity_only":
            return "WEAK"
        return "FAIL"
    if expected == "ingredients":
        # PASS only when back-of-pack path actually used photo INCI.
        if status < 400 and src == "ingredients_from_photo" and ingredients_n > 0:
            return "PASS"
        return "FAIL"
    if expected == "blurry":
        if status < 400:
            return "PASS"
        if status == 400 and code == "needs_better_photo" and elapsed <= 12:
            return "PASS"
        if status in {502, 503} and code == "server_busy" and elapsed <= 12:
            return "PASS"  # clear retryable guidance
        return "FAIL"
    if expected == "not_product":
        # Must NOT invent a product report.
        if status == 400 and code == "needs_better_photo" and elapsed <= 12:
            return "PASS"
        if status < 400 and src in {"ingredients_from_photo", "name_lookup", "identity_only"}:
            return "FAIL"
        if status in {502, 503} and code == "server_busy":
            return "FAIL"  # not the structured no-product guidance
        return "FAIL"
    return "FAIL"


def _plain_cause(eval_debug: dict | None, analysis_source: str | None) -> str:
    steps = (eval_debug or {}).get("lookup_steps") or []
    by = {s.get("step"): s for s in steps if isinstance(s, dict)}
    bits = []
    obf = by.get("open_beauty_facts") or {}
    web = by.get("web_search") or {}
    mk = by.get("model_knowledge") or {}
    if obf.get("result") == "hit":
        bits.append("OBF hit")
    elif obf.get("result") == "miss":
        bits.append(f"not on OBF ({obf.get('rejected') or 'miss'})")
    elif obf.get("result") == "skipped":
        bits.append("OBF skipped")
    if web.get("result") == "hit":
        bits.append(
            f"web hit chunks={web.get('grounding_chunk_count')} hosts={web.get('grounding_hosts')}"
        )
    elif web.get("result") == "miss":
        bits.append(f"web found nothing ({web.get('rejected') or 'miss'})")
    if mk.get("result") == "hit":
        bits.append(f"model hit n={mk.get('ingredient_count')}")
    elif mk.get("result") == "miss":
        why = mk.get("refusal_or_parse") or mk.get("why") or "declined"
        bits.append(f"model declined ({str(why)[:80]})")
    elif not mk:
        bits.append("model not attempted")
    src = (analysis_source or "").strip()
    if src == "identity_only":
        bits.append("final=identity_only")
    elif src == "name_lookup" and not bits:
        bits.append("lookup without scored verdict")
    return "; ".join(bits) if bits else "no lookup debug"


def _print_trace(folder: str, filename: str, body: dict) -> None:
    dbg = body.get("eval_debug") or {}
    ocr = dbg.get("ocr") or {}
    steps = dbg.get("lookup_steps") or []
    by = {s.get("step"): s for s in steps if isinstance(s, dict)}
    print(f"\n=== TRACE {folder}/{filename} ===")
    print(
        "OCR: brand={brand} name={name} product_type={ptype} language={lang} "
        "ingredient_candidate_tokens={tok}".format(
            brand=ocr.get("brand"),
            name=ocr.get("name"),
            ptype=ocr.get("product_type"),
            lang=ocr.get("language"),
            tok=ocr.get("ingredient_candidate_token_count"),
        )
    )
    obf = by.get("open_beauty_facts") or {}
    print(
        "OBF: query={q} hit/miss={r} candidates={c} best_score={s} chosen_ing={n}".format(
            q=obf.get("query"),
            r=obf.get("result"),
            c=obf.get("candidate_count"),
            s=obf.get("best_score"),
            n=obf.get("ingredient_count"),
        )
    )
    web = by.get("web_search") or {}
    print(
        "web_search: queries={q} raw_grounding_chunks={gc} hosts={h} "
        "ingredients_parsed={n} rejected={rej}".format(
            q=web.get("queries"),
            gc=web.get("grounding_chunk_count"),
            h=web.get("grounding_hosts"),
            n=web.get("ingredient_count"),
            rej=web.get("rejected"),
        )
    )
    mk = by.get("model_knowledge") or {}
    print(
        "model_knowledge: attempted={a} ingredient_count={n} refusal_or_parse={r}".format(
            a=mk.get("attempted", mk.get("result") is not None),
            n=mk.get("ingredient_count"),
            r=(mk.get("refusal_or_parse") or mk.get("why") or "")[:150],
        )
    )
    print(
        "final: analysis_source={src} ingredients_source={isrc} verification={v} "
        "reason={cause}".format(
            src=body.get("analysis_source"),
            isrc=body.get("ingredients_source"),
            v=body.get("verification"),
            cause=_plain_cause(dbg, body.get("analysis_source")),
        )
    )
    timing = dbg.get("timing_s") or {}
    if timing:
        print(
            "timing_s: ocr={o} lookup={l} analyze={a} (web/model inside lookup)".format(
                o=timing.get("ocr"),
                l=timing.get("lookup"),
                a=timing.get("analyze"),
            )
        )
    if (body.get("ingredients_source") or "") == "web_search":
        print(
            "WEB_SEARCH_PROOF raw_chunks={gc} hosts={h} ingredients={ings}".format(
                gc=web.get("grounding_chunk_count"),
                h=web.get("grounding_hosts"),
                ings=body.get("found_ingredients") or [],
            )
        )
        if not web.get("grounding_chunk_count"):
            print("BUG: ingredients_source=web_search but raw grounding_chunk_count is 0")


def _parse_usage_from_logs(log_text: str) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for line in log_text.splitlines():
        if "[gemini_usage]" not in line:
            continue
        m_op = re.search(r"op=(\w+)", line)
        if not m_op:
            continue
        op = m_op.group(1)
        nums: dict[str, int] = {}
        for key in ("prompt_tokens", "candidates_tokens", "total_tokens"):
            m = re.search(rf"{key}=(\d+)", line)
            if m:
                nums[key] = int(m.group(1))
        out[op] = nums
    return out


def _tier_label(body: dict) -> str:
    if body.get("analysis_source") == "identity_only":
        return "identity_only"
    if body.get("verification") == "unverified":
        return "unverified"
    if body.get("ingredients_partial") is True:
        return "partial"
    if body.get("analysis_source") == "name_lookup":
        return "name_lookup_verified"
    if body.get("analysis_source") == "ingredients_from_photo":
        return "photo_verified"
    return body.get("code") or "unknown"


def _run_via_testclient(pairs: list[tuple[str, Path]]) -> list[dict]:
    import io
    import logging

    from fastapi.testclient import TestClient
    from sqlmodel import Session

    from database import create_db_and_tables, engine
    from main import app
    from tests.helpers import (
        auth_header,
        create_profile,
        login_user,
        register_user,
        set_tier,
    )

    create_db_and_tables()
    # Live photo eval is not a rate-limit test — disable SlowAPI so pacing
    # alone does not turn a good OCR path into a false FAIL.
    from main import limiter as _lim

    _lim.enabled = False
    client = TestClient(app)
    email = "p50c.live.eval@example.com"
    try:
        register_user(client, email=email, password="Test1234!")
    except AssertionError:
        pass
    token = login_user(client, email=email, password="Test1234!")
    try:
        create_profile(client, token)
    except AssertionError:
        pass
    with Session(engine) as s:
        set_tier(s, email=email, tier="vip", days=30)

    debug = (os.environ.get("SCAN_EVAL_DEBUG") or "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    if debug:
        os.environ["SCAN_EVAL_DEBUG"] = "1"
    if (os.environ.get("SCAN_EVAL_FORCE_OBF_MISS") or "").strip():
        print(
            "NOTE: SCAN_EVAL_FORCE_OBF_MISS is set — OBF will be skipped "
            f"(value={os.environ.get('SCAN_EVAL_FORCE_OBF_MISS')!r})"
        )

    log_buf = io.StringIO()
    handler = logging.StreamHandler(log_buf)
    handler.setLevel(logging.INFO)
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)
    prev_level = root_logger.level
    root_logger.setLevel(logging.INFO)

    rows: list[dict] = []
    hard_fail_streak = 0
    try:
        for expected, photo in pairs:
            log_buf.seek(0)
            log_buf.truncate(0)
            data = photo.read_bytes()
            mime = "image/png" if photo.suffix.lower() == ".png" else "image/jpeg"
            t0 = time.perf_counter()
            r = client.post(
                "/scan/analyze",
                headers=auth_header(token),
                files={"image": (photo.name, data, mime)},
                data={"language": "en"},
            )
            if r.status_code == 429:
                print(f"429 on {expected}/{photo.name} — waiting 65s then retry once")
                time.sleep(65.0)
                t0 = time.perf_counter()
                r = client.post(
                    "/scan/analyze",
                    headers=auth_header(token),
                    files={"image": (photo.name, data, mime)},
                    data={"language": "en"},
                )
            elapsed = time.perf_counter() - t0
            try:
                body = r.json()
            except Exception:
                body = {"_raw": (r.text or "")[:300]}

            ingredients_n = len(body.get("found_ingredients") or [])
            analysis_source = body.get("analysis_source")
            code = body.get("code")
            if r.status_code >= 400 and not analysis_source:
                analysis_source = code or f"http_{r.status_code}"

            verdict = _classify_row(
                expected,
                status=r.status_code,
                analysis_source=body.get("analysis_source"),
                code=code,
                ingredients_n=ingredients_n,
                verification=body.get("verification"),
                elapsed=elapsed,
            )
            usage = _parse_usage_from_logs(log_buf.getvalue())
            row = {
                "file": photo.name,
                "folder": expected,
                "status": r.status_code,
                "code": code,
                "analysis_source": analysis_source,
                "ingredients_source": body.get("ingredients_source"),
                "verification": body.get("verification"),
                "ingredients_n": ingredients_n,
                "tier": _tier_label(body) if r.status_code < 400 else (code or "error"),
                "elapsed_s": round(elapsed, 2),
                "tok_ocr": usage.get("scan_ocr", {}).get("total_tokens"),
                "tok_lookup": usage.get("ingredient_lookup", {}).get("total_tokens"),
                "tok_analyze": usage.get("scan_analyze", {}).get("total_tokens"),
                "class": verdict,
            }
            rows.append(row)
            if debug:
                src = (body.get("analysis_source") or "").strip()
                needs_trace = src == "identity_only" or (
                    src == "name_lookup" and not body.get("medical_verdict")
                ) or (body.get("ingredients_source") == "web_search") or (
                    src == "name_lookup" and body.get("verification") == "unverified"
                )
                if needs_trace or body.get("eval_debug"):
                    _print_trace(expected, photo.name, body)
            if verdict == "FAIL" and r.status_code >= 500:
                hard_fail_streak += 1
                if hard_fail_streak >= 3:
                    print("STOP: 3 hard Gemini failures in a row — aborting to save quota.")
                    break
            else:
                hard_fail_streak = 0
            time.sleep(2.5)
            if r.status_code == 429:
                time.sleep(5.0)
    finally:
        root_logger.removeHandler(handler)
        root_logger.setLevel(prev_level)
    return rows


def _print_table(rows: list[dict]) -> None:
    headers = [
        "file",
        "folder",
        "status",
        "code",
        "analysis_source",
        "ingredients_source",
        "verification",
        "ingredients_n",
        "tier",
        "elapsed_s",
        "class",
    ]
    print(" | ".join(headers))
    print(" | ".join("---" for _ in headers))
    for row in rows:
        print(" | ".join(str(row.get(h, "")) for h in headers))

    print("\nTOTALS by folder:")
    folders = sorted({r["folder"] for r in rows})
    for folder in folders:
        sub = [r for r in rows if r["folder"] == folder]
        counts = {k: sum(1 for r in sub if r["class"] == k) for k in ("PASS", "WEAK", "FAIL")}
        print(f"  {folder}: PASS={counts['PASS']} WEAK={counts['WEAK']} FAIL={counts['FAIL']} (n={len(sub)})")

    mainstream = [r for r in rows if str(r.get("file", "")).lower().startswith("main_")]
    if mainstream:
        counts = {
            k: sum(1 for r in mainstream if r["class"] == k) for k in ("PASS", "WEAK", "FAIL")
        }
        print(
            f"  mainstream(main_*): PASS={counts['PASS']} WEAK={counts['WEAK']} "
            f"FAIL={counts['FAIL']} (n={len(mainstream)})"
        )
        if counts["WEAK"] >= max(1, len(mainstream) // 2):
            print(
                f"NOTE: mainstream mostly WEAK ({counts['WEAK']}/{len(mainstream)}) — "
                "lookup is not good enough for real well-known products."
            )

    # Before/after verdict estimate: previously any name_lookup/photo with score;
    # now only allow_verdict tiers.
    would_verdict_before = sum(
        1
        for r in rows
        if r["status"] < 400 and r.get("analysis_source") in {"ingredients_from_photo", "name_lookup"}
    )
    would_verdict_now = sum(
        1
        for r in rows
        if r["status"] < 400
        and r.get("tier") in {"photo_verified", "name_lookup_verified"}
    )
    print(
        f"\nVERDICT_COUNT before_policy≈{would_verdict_before} after_policy={would_verdict_now}"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--photos", type=Path, default=PHOTOS_DIR)
    args = parser.parse_args()

    _load_dotenv()
    from lib.services.gemini_key_guard import require_usable_gemini_key

    require_usable_gemini_key(os.environ.get("GEMINI_API_KEY"))
    os.environ["SECRET_KEY"] = os.environ.get("SECRET_KEY") or "p50c-live-eval-secret-key-32chars!"
    os.environ["DATABASE_URL"] = "sqlite:///./_p50c_live_eval.sqlite"
    # One eval user scans every photo; the per-user web cap must not skew results.
    os.environ.setdefault("WEB_LOOKUP_DAILY_CAP_PER_USER", "1000")

    photos_dir: Path = args.photos
    if not photos_dir.exists():
        print(f"PHOTOS_DIR_MISSING {photos_dir}")
        return 3
    pairs, missing = _collect_photos(photos_dir)
    if missing:
        print("MISSING_OR_EMPTY_HINT: " + ", ".join(missing) + " (folder missing)")
    empty = [c for c in EXPECTED_CLASSES if (photos_dir / c).is_dir() and not any(
        p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
        for p in (photos_dir / c).iterdir() if p.is_file()
    )]
    if empty:
        print("EMPTY_SUBFOLDERS: " + ", ".join(empty))
    if not pairs:
        print(f"PHOTOS_EMPTY_LABELED {photos_dir}")
        return 3

    rows = _run_via_testclient(pairs)
    _print_table(rows)
    fails = [r for r in rows if r["class"] == "FAIL"]
    for r in fails:
        print(f"FAIL_DETAIL {r['folder']}/{r['file']}: status={r['status']} code={r['code']} src={r['analysis_source']} tier={r['tier']}")
    if fails:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
