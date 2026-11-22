# SCAN-1 MAIN — migrations & post-deploy checks

Additive only. Failures at startup are logged, not fatal.

## New tables (via `SQLModel.metadata.create_all`)

- `product_catalog_entry` — full INCI lists only (`source_type` = `obf` | `photo_list`)
- `scan_conflicts` — Jaccard conflict log
- `scan_events` — internal cost/outcome meter (180-day retention)

## Additive ALTER on `missingproduct`

```sql
ALTER TABLE missingproduct ADD COLUMN IF NOT EXISTS variant VARCHAR DEFAULT '';
ALTER TABLE missingproduct ADD COLUMN IF NOT EXISTS country VARCHAR DEFAULT '';
ALTER TABLE missingproduct ADD COLUMN IF NOT EXISTS barcode VARCHAR;
ALTER TABLE missingproduct ADD COLUMN IF NOT EXISTS count INTEGER DEFAULT 1;
```

(SQLite omits `IF NOT EXISTS`; startup runner ignores duplicate-column errors.)

## Read-only verification (post-deploy)

```sql
SELECT column_name FROM information_schema.columns
WHERE table_name = 'missingproduct' ORDER BY 1;

SELECT COUNT(*) FROM product_catalog_entry;
SELECT COUNT(*) FROM scan_events;
SELECT COUNT(*) FROM scan_conflicts;

-- Web lists must not linger as shareable ingredient text:
SELECT COUNT(*) FROM scanhistory
WHERE ingredients_source = 'web_search'
  AND coalesce(ingredients_text, '') <> '';
```

## Optional purge (owners only)

`scripts/purge_web_cache.py` — dry-run by default; `--apply` clears
`ingredients_text` on historical `web_search` ScanHistory rows and rewrites
hashes. **Do not run against production from an agent session.**

## Notes

- Never DROP / DELETE / TRUNCATE in startup migrations.
- `pg_trgm` not required; fuzzy match uses rapidfuzz/Jaccard fallback.
- ODbL attribution TODO for OBF rows (`source_type=obf`) — see SCAN_RESOLUTION.md.
