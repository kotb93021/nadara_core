# Ciloria release checklist — first production push

Omar works on **Windows PowerShell**. Commands below are PowerShell-native
(`curl.exe`, `$Base`, backticks, `--data-binary "@file.json"`). Do **not** use
bash `$BASE`, `/dev/null`, or PowerShell’s `curl` alias (that is `Invoke-WebRequest`).

Ordered steps for pushing **nadara_core** (`main`) and **nadara_mobile** (`master`)
after ~10 days of local commits. Production DB still has the **pre-push** schema;
migrations run **automatically at API startup**.

Rollback of code is safe only because new columns are additive (nullable or
defaulted — see §D).

---

## 0. WIP backup push (BOTH repos, before anything else)

Creates remote backup branches **without** deploying (Railway deploys from `main` only).

```powershell
# nadara_core
cd C:\Users\omar\Desktop\nadara_core
git status --short
git push origin HEAD:refs/heads/wip/backup-2026-10-31

# nadara_mobile
cd C:\Users\omar\Desktop\nadara_mobile
git status --short
git push origin HEAD:refs/heads/wip/backup-2026-10-31
```

Record that both pushes succeeded before continuing.

---

## A. Railway Postgres backup (before any production push)

Production data is **test data**. A missed backup is a **risk, not a blocker**,
but **record which option you used**.

### Option 1 — Railway UI backup (preferred if the plan supports it)

1. Open Railway → **nadara_core** → **Postgres** plugin → **Data** / **Backups**.
2. If Backups exist on this plan: create a manual backup/snapshot; wait until complete.
3. If Backups are **not** available on the plan: skip to Option 2 and note
   `backup=pg_dump` in your release notes.

### Option 2 — `pg_dump` fallback (PowerShell)

Requires `pg_dump` on PATH and `DATABASE_URL` from Railway (do **not** paste the
URL into chat/tickets).

```powershell
# Set once from Railway Variables (do not commit / do not paste into chat)
$env:DATABASE_URL = "<paste-from-railway-postgres-variable>"

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$out = Join-Path $env:USERPROFILE "Desktop\nadara_pg_backup_$stamp.dump"
pg_dump --format=custom --file=$out $env:DATABASE_URL
Write-Host "Wrote $out"
```

### SQL verification (after deploy — §D)

**Do not assume `psql` is installed.** Run the §D queries in
**Railway → Postgres → Data → Query** if available, or with `psql` if installed:

```powershell
# Only if psql is on PATH:
psql $env:DATABASE_URL -c 'SELECT COUNT(*) FROM "user";'
psql $env:DATABASE_URL -c "SELECT COUNT(*) FROM scanhistory;"
psql $env:DATABASE_URL -c "SELECT COUNT(*) FROM rewards;"
psql $env:DATABASE_URL -c "SELECT COUNT(*) FROM points_ledger;"
```

---

## B. Push backend (`nadara_core` → `main`)

**Only after §0 + §A.** This is the production deploy trigger.

```powershell
cd C:\Users\omar\Desktop\nadara_core
git status --short
git log --oneline origin/main..HEAD
git push origin main
```

Railway start command (from `railway.toml`):

```text
uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}
```

Migrations are **automatic**: FastAPI lifespan calls `create_db_and_tables()` at
`main.py` lifespan → `database.py` (`SQLModel.metadata.create_all`,
`_apply_lightweight_migrations`, seed + `backfill_reward_english`), then
`ensure_banned_brands_ready()`. **No manual migrate command.**

Healthcheck: `railway.toml` sets `healthcheckPath = "/health"`
(`healthcheckTimeout = 100`). A deploy whose startup fails must not replace the
previous healthy deployment.

### Env vars to confirm on Railway (already used; no new required vars)

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | JWT signing (required) |
| `DATABASE_URL` | Postgres (required in prod) |
| `GEMINI_API_KEY` | LLM/vision (required — import crash if missing) |
| `GEMINI_LOOKUP_MODEL` | Optional ingredient-lookup model override |
| `WEB_LOOKUP_ENABLED` | Optional, default `true`. `false` skips the paid grounded web lookup (falls back to OBF → model_knowledge → identity_only, no error) |
| `WEB_LOOKUP_DAILY_CAP_PER_USER` | Optional, default `20`. Grounded web attempts per user per UTC day; over the cap the step is skipped silently. In-memory per process — resets on restart |
| `PORT` | Set by Railway |
| `PUBLIC_API_BASE_URL` | Absolute links / Paymob return |
| `PUBLIC_WEB_BASE_URL` | Email HTTPS links |
| `SENDGRID_API_KEY` / `SENDGRID_FROM_EMAIL` / `SENDGRID_FROM_NAME` | Transactional email |
| `SUPPORT_INBOX_EMAIL` | Support form inbox |
| `APP_DEEP_LINK_SCHEME` | Deep links (`ciloria`) |
| `PAYMOB_*` | Checkout (cards/wallets/HMAC/amounts) |
| `POINTS_ENABLED` | Award kill-switch (default `true`) |
| `CARE_COURSE_ENABLED` | Care-course kill-switch (default `true`). When `false`, `/api/v1/care-course/*` returns `feature_disabled`, chat ignores course context, and `GET /profile` sets `care_course_enabled: false` so the app hides course entry points. |
| `GUIDANCE_EXPERT_GATED_ENABLED` | Expert-gated guidance bullets (default `false`). When `false`, drug-class / strong-active / frequency bullets (`tier=expert_gated`) are omitted from scan guidance, routine missing guidance, care-course `look_for`, and chat context. When `true`, they are returned. |
| `REWARDS_REDEMPTION_ENABLED` | Keep `false` until partner catalog live |
| `PROMO_BETA_CODE` | Optional promo redeem code |

### Packaging proof — `lib/data/chat_banned_brands.txt`

- **No `.dockerignore`** in the repo.
- `Dockerfile` does `COPY . .`, so `lib/data/chat_banned_brands.txt` is in the image.
- Startup calls `ensure_banned_brands_ready()` and logs
  `chat_banned_brands loaded: N entries`. **Missing/empty file aborts startup.**

Also ship chat modules: `chat_brand_ban.py`, `chat_context.py`,
`chat_safety_assurance.py`, `chat_service.py`, `chat_templates.py`.
Safety phrases live **in code** (`_AR_PHRASES` / `_EN_PHRASES`).

---

## C. What to look for in Railway startup logs

Healthy first boot after this push should show uvicorn listening and **no**
traceback from `create_db_and_tables` / `_apply_lightweight_migrations` /
`ensure_banned_brands_ready`.

Expect:

- Log line: `chat_banned_brands loaded: N entries` (N ≥ 10).
- `GET /health` becomes 200 (Railway healthcheck).
- Lightweight `ALTER TABLE … ADD COLUMN` for:
  - `"user".language` (DEFAULT `'ar'`)
  - `scanhistory.product_category` (nullable)
  - `rewards.title_en`, `rewards.description_en` (DEFAULT `''`)
- Rewards English backfill for rows with empty EN (non-empty EN not overwritten).
- **Second restart** is a no-op (no schema errors; row counts unchanged).

Fail the release if you see:

- `UndefinedColumn` / `no such column` on `language`, `product_category`, `title_en`
- Crash on `import ai_service` (`GEMINI_API_KEY` missing)
- `chat_banned_brands.txt missing` / `empty` RuntimeError
- Healthcheck never passing

---

## D. SQL — verify new columns (real table names)

Run in **Railway → Postgres → Data → Query** (or `psql` if installed).

**Rollback note:** new columns must be **nullable or have a DEFAULT**. Otherwise a
code rollback would break inserts from the old ORM (which omits the new columns).
Verified in models/migrations:

| Column | Model / migration |
|---|---|
| `user.language` | `Field(default="ar")` + `DEFAULT 'ar'` |
| `scanhistory.product_category` | `Optional[str] = None` (nullable, no backfill) |
| `rewards.title_en` / `description_en` | `default=""` + `DEFAULT ''` |

```sql
-- user.language (include is_nullable)
SELECT column_name, data_type, column_default, is_nullable
FROM information_schema.columns
WHERE table_name = 'user' AND column_name = 'language';

-- scanhistory.product_category
SELECT column_name, data_type, column_default, is_nullable
FROM information_schema.columns
WHERE table_name = 'scanhistory' AND column_name = 'product_category';

-- rewards EN fields
SELECT column_name, data_type, column_default, is_nullable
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

## E. Curl smoke tests (real routes) — PowerShell

Replace `$Base` with the production host after deploy. For local rehearsal use
`http://127.0.0.1:8765`. Do **not** put real tokens/passwords in tickets/chat.

```powershell
$Base = "https://nadara-core-production.up.railway.app"
# Local rehearsal: $Base = "http://127.0.0.1:8765"

function Get-HttpCode([string]$Method, [string]$Url, [string]$BodyFile = $null, [hashtable]$Headers = @{}) {
  $args = @("-sS", "-o", "NUL", "-w", "%{http_code}", "-X", $Method, $Url)
  foreach ($k in $Headers.Keys) { $args += @("-H", "$k: $($Headers[$k])") }
  if ($BodyFile) { $args += @("-H", "Content-Type: application/json", "--data-binary", "@$BodyFile") }
  & curl.exe @args
  Write-Host ""
}

# --- Unauthenticated ---
Write-Host "GET /health"; Get-HttpCode GET "$Base/health"
# expect 200

Write-Host "GET /api/v1/chat/status (no token)"; Get-HttpCode GET "$Base/api/v1/chat/status"
Write-Host "GET /api/v1/rewards (no token)"; Get-HttpCode GET "$Base/api/v1/rewards"
Write-Host "GET /api/v1/points/balance (no token)"; Get-HttpCode GET "$Base/api/v1/points/balance"
Write-Host "GET /scan/history (no token)"; Get-HttpCode GET "$Base/scan/history"

$emptyJson = Join-Path $env:TEMP "ciloria_empty.json"
Set-Content -Path $emptyJson -Value "{}" -Encoding ascii
Write-Host "POST /api/v1/conflicts/check (no token)"; Get-HttpCode POST "$Base/api/v1/conflicts/check" $emptyJson
# expect 401 on each protected route above (rehearsed locally 2026-10-31)

# Auth error with language=en must include stable `code`
$badLogin = Join-Path $env:TEMP "ciloria_bad_login.json"
Set-Content -Path $badLogin -Value '{"email":"nobody@example.com","password":"wrong-pass"}' -Encoding ascii
Write-Host "POST /login?language=en (bad creds)"
curl.exe -sS -X POST "$Base/login?language=en" -H "Content-Type: application/json" --data-binary "@$badLogin"
Write-Host ""
# expect 401 JSON with "code":"invalid_credentials" and English detail

# --- Authenticated (after register/login locally or with a real JWT) ---
# $Token = "<jwt>"
# $auth = @{ Authorization = "Bearer $Token" }
#
# Write-Host "GET /api/v1/rewards?language=en"
# curl.exe -sS "$Base/api/v1/rewards?language=en" -H "Authorization: Bearer $Token"
# # expect 200 JSON array
#
# Write-Host "GET /api/v1/chat/status"
# curl.exe -sS "$Base/api/v1/chat/status" -H "Authorization: Bearer $Token"
# Write-Host "GET /api/v1/chat/status?context_type=home&language=en"
# curl.exe -sS "$Base/api/v1/chat/status?context_type=home&language=en" -H "Authorization: Bearer $Token"
# # expect 200 even on free tier (allowed may be false); home context adds greeting + suggested_questions
#
# $conflictBody = Join-Path $env:TEMP "ciloria_conflicts.json"
# Set-Content -Path $conflictBody -Value '{"products":[{"name":"Retinol Serum","ingredients_text":"Retinol, Aqua"},{"name":"AHA Toner","ingredients_text":"Glycolic Acid, Aqua"}],"language":"en"}' -Encoding ascii
# Write-Host "POST /api/v1/conflicts/check"
# curl.exe -sS -X POST "$Base/api/v1/conflicts/check" -H "Authorization: Bearer $Token" -H "Content-Type: application/json" --data-binary "@$conflictBody"
# # expect 200
```

Register a throwaway user for authenticated smokes (local only):

```powershell
$reg = Join-Path $env:TEMP "ciloria_reg.json"
$email = "prompt37_" + [guid]::NewGuid().ToString("N").Substring(0,8) + "@example.com"
Set-Content -Path $reg -Value (@{
  full_name = "Prompt37"
  email = $email
  password = "Test1234!"
  birth_date = "1995-01-01"
  city = "Cairo"
  country = "EG"
  language = "en"
} | ConvertTo-Json -Compress) -Encoding utf8
curl.exe -sS -X POST "$Base/register" -H "Content-Type: application/json" --data-binary "@$reg"

$login = Join-Path $env:TEMP "ciloria_login.json"
Set-Content -Path $login -Value (@{ email = $email; password = "Test1234!" } | ConvertTo-Json -Compress) -Encoding ascii
$loginResp = curl.exe -sS -X POST "$Base/login" -H "Content-Type: application/json" --data-binary "@$login"
$Token = ($loginResp | ConvertFrom-Json).access_token
Write-Host "TOKEN_LEN=$($Token.Length)"
```

Optional further authenticated smokes: `POST /scan/analyze`,
`POST /routine/from-products`, `POST /api/v1/chat/messages` with/without
`context` / `client_context`, and legacy `source` + `context_id`.

---

## F. Rollback plan

1. Railway → **nadara_core** → **Deployments** → redeploy the **previous successful**
   deployment (pre-push image).
2. Confirm `/health` 200 on the rolled-back revision.
3. **Do not DROP** the new columns. They are additive and defaulted/nullable
   (`user.language`, `scanhistory.product_category`, `rewards.title_en`,
   `rewards.description_en`). Old code ignores unknown columns; a code rollback
   alone is safe.
4. Restore from §A backup **only** if data was corrupted (should not be needed).

---

## G. Mobile (`nadara_mobile` → `master`) — APK

**Order matters:**

1. **Bump versionCode first** (own commit): `1.1.0+10` → `1.1.0+11` in `pubspec.yaml`.
2. **Wait** until backend §E smoke tests pass on production.
3. **Then** push `master` and build the signed APK.

```powershell
cd C:\Users\omar\Desktop\nadara_mobile
git status --short
git log --oneline origin/master..HEAD
# Only after backend smokes pass:
git push origin master
```

### Native plugins added since last released APK (vs prior `origin/master`)

| Package | Role |
|---|---|
| `url_launcher` (^6.3.1) | Open maps / external clinic links (Routine Safety) |
| `camera_platform_interface` / `plugin_platform_interface` | **dev_dependencies** only (fake camera tests) — not in release APK |

### Full release APK build (signed) — PowerShell

```powershell
cd C:\Users\omar\Desktop\nadara_mobile
flutter clean
flutter pub get
flutter analyze
flutter test
python tools\_verify_contrast.py
flutter build apk --release
# Artifact: build\app\outputs\flutter-apk\app-release.apk
```

### Signing — SAME key as installed APK v9

The new APK **must** be signed with the **same** upload/release key as the
currently installed v9. Otherwise Android refuses the update and the user must
uninstall v9 first (losing local app data).

Repo config (`android/app/build.gradle.kts`):

- Release builds use `android/key.properties` → `signingConfigs.release`
  (`storeFile`, `keyAlias`, passwords).
- If `key.properties` is missing, Gradle falls back to the **debug** key — **do
  not ship that**.

Confirm before installing over v9:

```powershell
# Requires JDK keytool. Paths come from android/key.properties (do not commit).
keytool -list -v -keystore "<storeFile-from-key.properties>" -alias "<keyAlias>"
# Compare SHA-256 certificate fingerprint with the installed v9 APK:
#   apksigner verify --print-certs path\to\v9.apk
# Or: Android Studio → Build → Analyze APK → both APKs must share the same cert.
```

---

## H. Compatibility check (old APK v9 AFTER backend deploy, BEFORE new APK)

After §B–§E succeed and **before** installing the new APK:

1. On one physical phone, keep **APK v9** installed (do not update yet).
2. Point it at production (same Railway URL already baked into v9).
3. Manually: **login → scan a product → open history → open chat → open rewards**.
4. **Nothing may crash.** Additive API fields are fine; missing new fields on the
   server must not break old parsers (already covered by mobile legacy tests).
5. Only then install the new signed APK (`+11`) over v9.

---

## Ship notes (new APK)

- Home quick-actions bar with labels.
- Chat grounding (context chip, greeting, `context` / `client_context`).
- Scan guidance card (no product alternatives).
- Routine from-products missing `reason_code` / categories UI.
- Localized API errors by stable `code`.
- Face-scan **7-tap diagnostics overlay** remains **gated** (`showDiagnostics`
  defaults false; 7 taps on “Live scan” label within 3s). Safe to ship for
  support; displays brightness/faces/size/center/yaw-pitch-roll/gate/good-frames
  only — no PII/tokens.

---

## I. Release — backend main + mobile 1.1.0+12 (PROMPT 47)

Ordered PowerShell steps. **No push/deploy from the readiness agent** — run these
yourself when ready.

### I.0 Preflight

```powershell
cd C:\Users\omar\Desktop\nadara_core
git status --short
git log --oneline origin/main..HEAD
cd C:\Users\omar\Desktop\nadara_mobile
git status --short
git log --oneline origin/master..HEAD
# Confirm pubspec is 1.1.0+12
Select-String -Path pubspec.yaml -Pattern '^version:'
```

### I.1 Railway DB backup first

Same as §A (Railway Postgres → Data → Backups, or `pg_dump`). Record the backup
id/timestamp in release notes.

### I.2 WIP backup push (both repos)

```powershell
$stamp = Get-Date -Format 'yyyy-MM-dd'
cd C:\Users\omar\Desktop\nadara_core
git push origin HEAD:refs/heads/wip/backup-p47-$stamp
cd C:\Users\omar\Desktop\nadara_mobile
git push origin HEAD:refs/heads/wip/backup-p47-$stamp
```

### I.3 Push core to `main` (deploys on Railway)

```powershell
cd C:\Users\omar\Desktop\nadara_core
git push origin HEAD:main
```

### I.4 Watch Railway startup logs

Expect (no traceback):

- `chat_banned_brands loaded: N entries` (N was **186** in local dry-run)
- Lightweight migrations / `create_all` for new objects:
  - table **`user_course`**
  - `scanhistory.product_brand`, `product_name`, `custom_display_name`
  - `scanhistory.ingredients_source`, `analysis_source` (PROMPT 50 — additive)
  - `user_latest_routine.goals`, `result_summary`
  - (idempotent) rewards EN backfill; points rules halved (ceil); scan
    `product_category` legacy→canonical rewrite
- `GET /health` → 200
- **Second restart** is a no-op (no duplicate rewards/rules; ledger unchanged)

### I.5 SQL check (Railway Postgres → Query)

```sql
SELECT to_regclass('public.user_course') AS user_course_table;
SELECT column_name, data_type, is_nullable
FROM information_schema.columns
WHERE table_name = 'scanhistory'
  AND column_name IN ('product_brand','product_name','custom_display_name','product_category')
ORDER BY column_name;
SELECT column_name, data_type, is_nullable
FROM information_schema.columns
WHERE table_name = 'user_latest_routine'
  AND column_name IN ('goals','result_summary')
ORDER BY column_name;
SELECT column_name FROM information_schema.columns
WHERE table_name = 'user_course' ORDER BY column_name;
SELECT event_type, points FROM points_rule
WHERE event_type IN ('app_open','routine_morning','scan_daily')
ORDER BY event_type;
```

### I.6 Optional env vars (defaults — prod works with NONE set)

| Variable | Default | Effect if unset |
|---|---|---|
| `CARE_COURSE_ENABLED` | `true` | Care-course on |
| `GUIDANCE_EXPERT_GATED_ENABLED` | `false` | No `expert_gated` bullets |
| `REWARDS_REDEMPTION_ENABLED` | `false` | Redeem stays off (pre-existing) |

Do **not** set `GUIDANCE_EXPERT_GATED_ENABLED=true` in prod until expert review.

### I.7 Old-APK check (+11 / commit `0e5e828`)

Keep the installed **1.1.0+11** APK. After backend deploy, manually:
login → product scan → history → chat → points/rewards.
Expect: **no crash**. New error payloads may include `guidance` (ignored by +11
UI beyond `detail`); new endpoints (care-course / routine goals) are unused by +11.

### I.8 Push mobile + build APK +12

```powershell
cd C:\Users\omar\Desktop\nadara_mobile
git push origin HEAD:master
flutter clean
flutter pub get
flutter analyze
flutter test
python tools\_verify_contrast.py
flutter build apk --release
# Artifact: build\app\outputs\flutter-apk\app-release.apk
```

### I.9 Install notes

1. **Uninstall the old app first** if the signing key differs or side-load
   conflicts; otherwise update in place with the **same** release keystore.
2. Open **Profile** → footer must show **`Ciloria 1.1.0 (build 12)`**
   (`PackageInfo` via `_ProfileAppVersionFooter` in `profile_screen.dart`).

### I.10 Rollback

- **Backend:** Railway → prior successful deployment. Do **not** DROP
  `user_course` or new columns (additive).
- **Mobile:** reinstall prior `+11` APK; backend remains backward-compatible
  for old parsers on core scan/history/points shapes.
- Restore §I.1 backup only if data corruption is confirmed.

### I.11 Unauthenticated smoke (rehearse locally)

```powershell
$Base = "http://127.0.0.1:8000"   # or production URL after deploy
curl.exe -sS "$Base/"
curl.exe -sS "$Base/health"
curl.exe -sS -o NUL -w "delete-account:%{http_code}`n" "$Base/delete-account"
```


## PROMPT 50C — eval-only flags (never enable in production)

- `SCAN_EVAL_DEBUG=1` — attach OCR/lookup debug to scan responses (dev/eval only).
- `SCAN_EVAL_FORCE_OBF_MISS=1` — skip Open Beauty Facts to exercise web_search / model_knowledge paths (eval cost measurement only).
Both default **off**. Do not set them on Railway.

## PROMPT 51 — 429 codes (no new env vars)

- Per-minute limits (`/scan/analyze`, `/login`, checkout, points) → `{"code": "rate_limited"}` ("wait a minute").
- Longer windows (`/support/contact` 5/hour) → `{"code": "rate_limited_long"}` ("try again a bit later").
- Envelope stays `{detail, code, guidance}`. Older apps (+11) show `detail` text for unknown codes.

## PROMPT 52 — web lookup cost guard (optional env vars)

- `WEB_LOOKUP_ENABLED` (default `true`) and `WEB_LOOKUP_DAILY_CAP_PER_USER` (default `20`) — see the env table above. Neither is required.
- Watch usage in Railway logs: `web_lookup_daily_count date=YYYY-MM-DD count=N` (one line per grounded attempt, per process) and `web_lookup_capped cap=N` (no user ids).
- Pricing reference: Google Search grounding = 5,000 free queries/month, then $14 per 1,000 queries; each grounded scan issues ~2–3 queries.
