# Test behaviour changes

| test | old behaviour | new behaviour | prompt |
|---|---|---|---|
| `tests/test_prompt46_contract_fixtures.py` `build_all_fixtures` | Fixture generation read the real clock, so `points_summary.json` (`day_key` / `week_key`) changed with the date the suite ran and a full `pytest` left the repo dirty | `_freeze_fixture_clock(monkeypatch)` pins `points_service._utcnow` / `_utcnow_aware` to `FIXTURE_NOW = 2026-01-15T12:00:00Z` before any fixture is built; assertions unchanged | 54 Step 9 — **(c) test harness bug**: non-deterministic fixtures |
| `tests/test_prompt52_migrations.py` `test_statement_lists_unchanged` | Asserted PG list `(33, 9f499e17426faccb)` and SQLite `(32, dd31e780aa7305c7)` | Asserts PG `(37, 98a282bb699e3724)` and SQLite `(36, c3fc111d733d4cd7)` after adding `sensitivity_mode` / `sensitivity_triggers` columns + NULL-only backfill | 55A — **(b) intended behaviour change**: additive profile columns |
