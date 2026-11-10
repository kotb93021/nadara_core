# Deprecations

## `POST /skin-type/analyze`

| Field | Value |
|-------|--------|
| Endpoint | `POST /skin-type/analyze` |
| Deprecated since | PROMPT 40 (questionnaire path is the supported client flow) |
| Status | Still working for old APKs |
| Logging | Every call increments `SKIN_TYPE_ANALYZE_DEPRECATED_CALLS` and emits a warning (image bytes are never logged) |
| **PROPOSED** removal date | **2027-02-01** (PROPOSAL — Omar decides) |
| Removal condition | No calls in the last 30 days of logs |

New clients must use the skin-type questionnaire / profile update path instead of this selfie classifier.
