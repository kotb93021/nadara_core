# SCAN-1 — scan resolution (Omar product decisions)

## 1) No user-facing ingredient provenance

Ingredient provenance (`source_type`, `source_url`, `status`, `confirmations`, and the former client fields `from_web` / `ingredients_source` / `ingredients_source_label` / `lookup_notice` / `grounding_host`) stays **internal only** (database + `scan_events`).

- `/scan/analyze` and related client responses must not expose those fields.
- AR/EN resource strings must not say ingredients came from the web / an online source.
- A web-validated (or OBF / name-lookup) scored result is served as a **normal report** (`analysis_source=ingredients_from_photo`, empty client notice). Internal DB still stores the real `ingredients_source`.

## 2) Photograph-only ingredients (no manual entry)

There is no type/paste analyze path, no Form `ingredients_text` on `/scan/analyze`, and no `manual` source_type / private-until-confirmed layer.

Flow when the back label is unreadable:

1. `needs_back_label` (+ retake guidance).
2. After **2** failed back-label attempts (client-counted), show a final honest **no-verdict** message and `POST /scan/missing-products` to record the product in `missing_products`.
