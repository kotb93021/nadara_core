# Ciloria release checklist — first production push

Ordered steps for pushing **nadara_core** (`main`) and **nadara_mobile** (`master`) after ~10 days of local commits. Production DB still has the **pre-push** schema; migrations run **automatically at API startup**.

**Do not skip the DB backup.** Rollback of code is safe only because new columns are additive.

---

## A. Railway Postgres backup (before any push)

1. Open Railway → **nadara_core** → **Postgres** plugin → **Data** / **Backups**.
2. Create a manual backup (or snapshot) and wait until status is complete.
3. Optional CLI verification that you can connect (read-only):

```bash
# From a machine with psql + Railway DATABASE_URL (do not paste the URL into chat/logs)
psql "$DATABASE_URL" -c "SELECT COUNT(*) FROM \"user\";"
psql "$DATABASE_URL" -c "SELECT COUNT(*) FROM scanhistory;"
psql "$DATABASE_URL" -c "SELECT COUNT(*) FROM rewards;"
psql "$DATABASE_URL" -c "SELECT COUNT(*) FROM points_ledger;"
```

---

## B. Push backend (`nadara_core` → `main`)

```bash
cd /path/to/nadara_core
git status                    # working tree should be clean of intentional release files
git log --oneline origin/main..HEAD
git push origin main          # Railway deploys from main (Dockerfile + uvicorn)
```

Railway start command (from `railway.toml`):

```text
uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}
```

Migrations are **automatic**: FastAPI lifespan calls `create_db_and_tables()` at
`main.py:178` → `database.py:55-61` (`SQLModel.metadata.create_all`,
`_apply_lightweight_migrations`, seed + `backfill_reward_english`). **No manual
migrate command.**

### Env vars to confirm on Railway (already used; no new required vars in this push)

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | JWT signing (required) |
| `DATABASE_URL` | Postgres (required in prod) |
| `GEMINI_API_KEY` | LLM/vision (required — import crash if missing) |
| `GEMINI_LOOKUP_MODEL` | Optional ingredient-lookup model override |
| `PORT` | Set by Railway |
| `PUBLIC_API_BASE_URL` | Absolute links / Paymob return |
| `PUBLIC_WEB_BASE_URL` | Email HTTPS links |
| `SENDGRID_API_KEY` / `SENDGRID_FROM_EMAIL` / `SENDGRID_FROM_NAME` | Transactional email |
| `SUPPORT_INBOX_EMAIL` | Support form inbox |
| `APP_DEEP_LINK_SCHEME` | Deep links (`ciloria`) |
| `PAYMOB_*` | Checkout (cards/wallets/HMAC/amounts) |
| `POINTS_ENABLED` | Award kill-switch (default `true`) |
| `REWARDS_REDEMPTION_ENABLED` | Keep `false` until partner catalog live |
| `PROMO_BETA_CODE` | Optional promo redeem code |

**Ship with the deploy:** `lib/data/chat_banned_brands.txt` and chat modules
(`chat_brand_ban.py`, `chat_context.py`, `chat_safety_assurance.py`,
`chat_service.py`, `chat_templates.py`). Safety phrases live **in code**
(`chat_safety_assurance.py` `_AR_PHRASES` / `_EN_PHRASES`), not a separate data file.

---

## C. What to look for in Railway startup logs

Healthy first boot after this push should show uvicorn listening and **no**
traceback from `create_db_and_tables` / `_apply_lightweight_migrations`.

Expect (or tolerate as silent success):

- App process starts; `GET /health` becomes 200.
- Lightweight `ALTER TABLE … ADD COLUMN` for:
  - `"user".language`
  - `scanhistory.product_category`
  - `rewards.title_en`, `rewards.description_en`
  - (plus any older additive columns still no-op’ing)
- Rewards English backfill for rows with empty `title_en` / `description_en`
  (non-empty English must not be overwritten).
- **Second restart** must be a no-op (no schema errors, row counts unchanged).

Fail the release if you see:

- `UndefinedColumn` / `no such column` on `language`, `product_category`, `title_en`
- Crash on `import ai_service` (`GEMINI_API_KEY` missing)
- Repeated migration exceptions that leave the process down

---

## D. SQL — verify new columns (real table names)

```sql
-- user.language
SELECT column_name, data_type, column_default
FROM information_schema.columns
WHERE table_name = 'user' AND column_name = 'language';

-- scanhistory.product_category
SELECT column_name, data_type, is_nullable
FROM information_schema.columns
WHERE table_name = 'scanhistory' AND column_name = 'product_category';

-- rewards EN fields
SELECT column_name, data_type, column_default
FROM information_schema.columns
WHERE table_name = 'rewards'
  AND column_name IN ('title_en', 'description_en')
ORDER BY column_name;

-- Spot-check data preserved
SELECT COUNT(*) AS users FROM "user";
SELECT COUNT(*) AS scans FROM scanhistory;
SELECT COUNT(*) AS rewards FROM rewards;
SELECT id, title, title_en, description_en FROM rewards ORDER BY id LIMIT 10;
```

---

## E. Curl smoke tests (real routes)

Replace `BASE` with the production API host (no trailing slash). Do **not** put
real tokens or passwords in tickets/chat.

```bash
BASE="https://nadara-core-production.up.railway.app"

# Health
curl -sS -o /dev/null -w "%{http_code}\n" "$BASE/health"
# expect 200

# Protected routes → 401 without token
curl -sS -o /dev/null -w "%{http_code}\n" "$BASE/api/v1/chat/status"
curl -sS -o /dev/null -w "%{http_code}\n" "$BASE/api/v1/rewards"
curl -sS -o /dev/null -w "%{http_code}\n" "$BASE/api/v1/points/balance"
curl -sS -o /dev/null -w "%{http_code}\n" "$BASE/scan/history"
curl -sS -o /dev/null -w "%{http_code}\n" -X POST "$BASE/api/v1/conflicts/check" \
  -H "Content-Type: application/json" -d '{}'
# expect 401 (or 403) on each

# Rewards with language=en (needs a real JWT)
curl -sS "$BASE/api/v1/rewards?language=en" \
  -H "Authorization: Bearer $TOKEN"
# expect 200 JSON array; title/description English where backfilled

# Auth error with language=en must include stable `code`
curl -sS -X POST "$BASE/login?language=en" \
  -H "Content-Type: application/json" \
  -d '{"email":"nobody@example.com","password":"wrong-pass"}'
# expect 401 JSON with "code":"invalid_credentials" and English detail

# Chat status (auth) — greeting additive when context query present
curl -sS "$BASE/api/v1/chat/status" -H "Authorization: Bearer $TOKEN"
curl -sS "$BASE/api/v1/chat/status?context_type=home&language=en" \
  -H "Authorization: Bearer $TOKEN"
```

Optional authenticated smokes (same token): `POST /scan/analyze`,
`POST /routine/from-products`, `POST /api/v1/conflicts/check`,
`POST /api/v1/chat/messages` with and without `context` / `client_context`,
and legacy `source` + `context_id` only.

---

## F. Rollback plan

1. Railway → **nadara_core** → **Deployments** → redeploy the **previous successful** deployment (pre-push image).
2. Confirm `/health` 200 on the rolled-back revision.
3. **Do not DROP** the new columns. They are additive (`user.language`,
   `scanhistory.product_category`, `rewards.title_en`, `rewards.description_en`).
   Old code ignores unknown columns; a code rollback alone is safe.
4. Restore from the A-step backup **only** if data was corrupted (should not be
   needed for this additive migration).

---

## G. Mobile (`nadara_mobile` → `master`) — APK

```bash
cd /path/to/nadara_mobile
git status
git log --oneline origin/master..HEAD
git push origin master
```

### VersionCode bump

Current `pubspec.yaml`: `version: 1.1.0+10` → bump **versionCode** (after `+`)
before store/APK release, e.g. `1.1.0+11` (or next Play integer).

### Native plugins added since last released APK (vs `origin/master`)

| Package | Role |
|---|---|
| `url_launcher` (^6.3.1) | Open maps / external clinic links (Routine Safety) |
| `camera_platform_interface` / `plugin_platform_interface` | **dev_dependencies** only (fake camera tests) — not shipped in release APK |

Pre-existing native plugins still in the app: `camera`, `google_mlkit_face_detection`,
`image_picker`, `flutter_local_notifications`, `webview_flutter`, `app_links`, etc.

### Full release APK build (signed)

```bash
flutter clean
flutter pub get
flutter analyze
flutter test
python tools/_verify_contrast.py
flutter build apk --release
# Artifact: build/app/outputs/flutter-apk/app-release.apk
```

Signing: use the existing Android release keystore / Play App Signing config
already configured for Ciloria (do not commit keystore or passwords).

### Ship notes for this APK

- Home quick-actions bar with labels.
- Chat grounding (context chip, greeting, `context` / `client_context`).
- Scan guidance card (no product alternatives).
- Routine from-products missing `reason_code` / categories UI.
- Localized API errors by stable `code`.
- Face-scan **7-tap diagnostics overlay** remains **gated** (`showDiagnostics`
  defaults false; 7 taps on “Live scan” label within 3s). Safe to ship for
  support; displays brightness/faces/size/center/yaw-pitch-roll/gate/good-frames
  only — no PII/tokens.
