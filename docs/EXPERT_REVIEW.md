# Expert review registry (PROMPT 46)

Markers must NOT appear in user-visible API / UI strings.
Use this file + code comments instead of embedding `TODO(expert-review)` in copy.

| Key | Where used | What needs review |
|-----|------------|-------------------|
| care_course.reason.* | `lib/services/care_course_builder.py` `_REASON` | Concern→reason one-liners (ar/en) |
| care_course.weekly_outline | `care_course_builder.py` `_weekly_outline` | Week titles + bullets |
| care_course.cautions | `care_course_builder.py` `_cautions` | Retinoid/pregnancy/derm lines |
| care_course.disclaimer | `care_course_builder.py` `build_care_course` | Footer disclaimer |
| care_course.titles | `care_course_builder.py` `_TITLES` | Course titles |
| guidance.category_nudge | `lib/services/ingredient_guidance.py` `_CATEGORY_NUDGE` | Per-category type/why |
| guidance.skin_look_for | `ingredient_guidance.py` `_skin_look_for_rows` | Look-for by skin type |
| guidance.concern_rows | `ingredient_guidance.py` `_concern_rows` | Look-for by concern |
| guidance.texture_tip | `ingredient_guidance.py` `_TEXTURE_TIP` | Texture tips |
| guidance.disclaimer | `ingredient_guidance.py` `_DISCLAIMER` | Educational disclaimer |
| routine.missing_reason | `owned_products_eligibility.py` `_missing_reason` | Missing-core short reasons |
| routine.goal_notes | `routine_from_products_v2.py` `_GOAL_NOTES` | Goal one-liners |
