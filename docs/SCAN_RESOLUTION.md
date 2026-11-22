# SCAN-1 MAIN — scan resolution

## Ladder (no back-label photo requests)

`resolve_ingredients(identity)`:

1. **catalog** (full list) → `ingredient_basis=full`
2. **Open Beauty Facts** (barcode else name; UA from env with safe default; ≤3s) → full
3. **web_search slot** (existing Gemini Google Search grounding; see below)
4. **photo list** (`extracted_inci_text` / back-label-with-ingredients) if validators pass → full; store as `pack_validated`
5. **printed info** from `identity.claims` (active/percentage) + single-ingredient pack name via dictionary → `partial` (never stored in catalog)
6. **none** → final message + `missing_products` row

Budget: `SCAN_RESOLUTION_BUDGET_SECONDS` (default **6**) for steps 2–3.

## Owner decisions (2026-11-22)

- **No** “photograph the back label” flow in the new mobile build.
- Every scan uses available information (catalog / OBF / photo list / printed pack text). Result is the **normal report**. Completeness/source never shown to the user.
- `ingredient_basis` = `full|partial|none` is **INTERNAL ONLY** (`scan_events`).
- Never invent ingredients from model memory for users.
- **Web search: deferred (legal check pending)** — see section below. Existing path kept as the single slot; no new Serper/scrape/page-fetch.

## Config (all optional; safe defaults)

| Key | Default | Meaning |
|-----|---------|---------|
| `SCAN_MODEL_KNOWLEDGE_ENABLED` | OFF | User ladder never calls model memory |
| `SCAN_WEB_SEARCH_ENABLED` | ON (absent=ON) | Web slot kill switch; also `WEB_LOOKUP_ENABLED` |
| `WEB_LOOKUP_DAILY_CAP_PER_USER` | 20 | Grounded attempts / user / UTC day |
| `SCAN_RESOLUTION_BUDGET_SECONDS` | 6 | OBF+web budget |
| `SCAN_EVENTS_HMAC_KEY` | derived from `SECRET_KEY` | Optional override for `user_hash` |
| `SCAN_EVAL_DIR` | unset | Live eval photo dir (outside repos) |

## Web search: deferred (legal check pending)

Existing path (`lookup_via_web_search`): Gemini with **Google Search grounding tool**, then a second no-tool extract that keeps only tokens literally present in grounded text. Requires ≥1 grounding chunk. Search Suggestions are not specially displayed to users (client never shows provenance). **Today (pre-Decision 2 leftovers):** extracted lists could land on that user’s `ScanHistory`; Decision 2 now blanks web lists on save and disables cross-user cache for `web_search` rows. Web never writes the catalog. Lawyer note: do not change display behavior beyond provenance already stripped by PATCH.

`SEARCH_BLOCKED_DOMAINS`: inkeedecoder.com, incidecoder.com, skinsort.com, skincarisma.com.

## Catalog statuses

`pack_validated` | `obf_validated` | `verified` (≥2 confirmations) | `conflict`

Ranking: verified > pack_validated > obf_validated. ODbL attribution TODO for OBF rows.

## Retired back-label flow

Prompt 53 / PATCH loop (`needs_back_label` → retake → 2 fails → missing) is retired in the **new** mobile build. Legacy wire for +11/+12/+13: none / unreadable / multi-product still use code `needs_back_label` with **neutral** server notice text (no back-photo ask). New clients: `needs_single_product`, `retake_hint`, `category_resolved`.

## Residual risks

- Vision may still misread brand vs shop signage until structured identity prompt is fully live on every OCR call.
- Partial printed-info sets can be short; pass rule unchanged (owner-accepted).
- OBF licensing (ODbL) purge-by-`source_type` supported; attribution TODO.
