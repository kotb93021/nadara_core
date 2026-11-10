# Privacy notes (feeds the privacy policy)

What each feature sends or stores. Keep this accurate when endpoints change.

| Feature | Sent / stored | Notes |
|---------|---------------|--------|
| Support message | Subject, details, contact email, **subscription plan**, **app version** | Server receives and stores/forwards the ticket payload. |
| Chat (Ask Ciloria) | User message + **grounding context** (latest scan, routine, **care course**, cycle phase) | Context is built server-side and sent to Gemini. No avatar bytes. |
| Daily tip | `local_date` + `tz_offset_minutes` (plus auth) | Used to pick the tip day; tip text returned to the client. |
| Avatar | **Local device only** | Never uploaded to the server. |
| Points ledger | Event awards, balance, ledger rows | Server-authoritative; client may report allowlisted habit events. |
| Care course | Face-scan-derived plan (type, focus, duration, weekly outline) | Created/replaced via `POST /api/v1/care-course/start`; active course readable via `current`. |
| Product scan | Ingredient text / image for OCR, skin profile, language | Analysis result + optional guidance stored in scan history. |
| Face scan | Selfie image for scoring | Scores/concerns stored; drives care-course type when started. |
