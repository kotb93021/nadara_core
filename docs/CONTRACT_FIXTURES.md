# Contract fixtures (core ↔ mobile)

Shared JSON fixtures live in:

- Core: `tests/fixtures/contract/`
- Mobile: `test/fixtures/contract/`

## Regenerate (core)

From `nadara_core`, regenerate fixtures with the repo’s contract regen path
(see `tests/test_prompt46_contract_fixtures.py` and any
`scripts/regen_contract_fixtures*` helper if present). Commit the updated
JSON in core first.

## Sync into mobile

From `nadara_mobile` (PowerShell):

```powershell
.\scripts\sync_contract_fixtures.ps1 -CoreRepoPath "C:\Users\omar\Desktop\nadara_core"
```

The script copies every file from core’s contract folder into mobile’s, then
prints a SHA-256 table (`file`, core hash, mobile hash, `MATCH`/`DIFF`) and
exits non-zero if any `DIFF` remains.
