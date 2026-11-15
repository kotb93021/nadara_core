# Privacy / data inventory notes

## Sensitivity preferences (PROMPT 55A)

- **Fields:** `sensitivity_mode` (`none` | `all` | `specific`) and `sensitivity_triggers` (list of codes: fragrance, vitamin_c, retinoids, acids, essential_oils).
- **Classification:** health-related preference data (what she says bothers her skin).
- **Storage:** columns on `skinprofile`, returned on profile GET/PUT; legacy `sensitivity_level` remains for older apps.
- **Processing:** values are included in Gemini prompts for product scan analysis, chat context snapshots, and (where relevant) routine/guidance personalization.
- **UI:** chosen in onboarding and editable in profile; a one-time Home tip may invite existing "all" users to refine their choice.
