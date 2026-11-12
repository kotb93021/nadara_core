# Expert review registry (PROMPT 46)

Markers must NOT appear in user-visible API / UI strings.
Use this file + code comments instead of embedding `TODO(expert-review)` in copy.

| Key | Where used | What needs review |
|-----|------------|-------------------|
| care_course.reason.* | `lib/services/care_course_builder.py` `_REASON` | Concern→reason one-liners (ar/en) |
| care_course.weekly_outline | `care_course_builder.py` `_weekly_outline` | Week titles + bullets (adapt / intro / patch / space / comfort / re-scan) |
| care_course.duration | `care_course_builder.py` `_duration_days` | Default care 56d (severe) / 42d; maintenance 28d — scale with focus count via week slots |
| care_course.cautions | `care_course_builder.py` `_cautions` | Retinoid/pregnancy/derm lines |
| care_course.disclaimer | `care_course_builder.py` `build_care_course` | Footer disclaimer |
| care_course.titles | `care_course_builder.py` `_TITLES` | Course titles |
| care_course.display_labels | `data/display_labels.json` | Category + concern display names (ar/en) |
| guidance.category_nudge | `lib/services/ingredient_guidance.py` `_CATEGORY_NUDGE` | Per-category type/why |
| guidance.category_extra | `ingredient_guidance.py` `_CATEGORY_EXTRA` | New category-only look_for bullets (PROMPT 46C) |
| guidance.skin_look_for | `ingredient_guidance.py` `_skin_look_for_rows` | Look-for by skin type (tagged; oily greasy lines must not leak to dry/sensitive) |
| guidance.concern_rows | `ingredient_guidance.py` `_concern_rows` | Look-for by concern |
| guidance.texture_tip | `ingredient_guidance.py` `_TEXTURE_TIP` | Texture tips |
| guidance.disclaimer | `ingredient_guidance.py` `_DISCLAIMER` | Educational disclaimer |
| routine.missing_reason | `owned_products_eligibility.py` `_missing_reason` | Missing-core short reasons |
| routine.goal_notes | `routine_from_products_v2.py` `_GOAL_NOTES` | Goal one-liners |
| api_errors.catalog | `lib/services/api_errors.py` `ERROR_CATALOG` | All user-facing API error strings (ar/en) |
| guidance.why_scan_next | `ingredient_guidance.py` `build_scan_guidance` | Top-level why + scan_next lines |
| chat.brand_ban_fallback | `chat_brand_ban.py` | Brand-ban refusal fallback copy |
| chat.safety_assurance | `chat_safety_assurance.py` | Assurance fallback copy |

## PROMPT 46C — new category-appropriate look_for bullets (`_CATEGORY_EXTRA`)

Each bullet is category-tagged only (skin `*`). Plain language; no brand names; no medical claims; no «آمن» / "safe".

| Category | EN type | EN why | AR type | AR why |
|----------|---------|--------|---------|--------|
| cleansers_removers | creamy or gentle gel cleanser | Cleanses while keeping skin comfortable. | غسول كريمي أو جل لطيف | ينضّف وبيرطب إحساس البشرة في نفس الوقت. |
| cleansers_removers | without harsh sulfates if skin feels dry | Strong cleansers can leave skin feeling stripped. | من غير كبريتات قاسية لو بشرتك ناشفة | المنظفات القوية ممكن تنشّف زيادة. |
| toners_mists | toner with humectants like glycerin | Hydrates without a sticky finish. | تونر فيه مرطبات زي الجليسرين | بيرطّب من غير ما يلمّع زيادة. |
| toners_mists | calming mist as needed | Not a substitute for moisturizer. | رذاذ مهدّئ للاستخدام حسب الحاجة | مش بديل عن المرطب. |
| serums_treatments | one new serum at a time | So you can tell what suits you. | سيروم واحد جديد في المرة | عشان تعرفي إيه اللي ناسبك. |
| serums_treatments | gentle evening starts | Evenings are calmer if you feel a mild warmth. | بدايات هادية بالليل | الليل أهدى لو في إحساس دفء خفيف. |
| exfoliators | exfoliate about twice a week to start | Increase only if skin stays comfortable. | تقشير مرتين في الأسبوع كبداية | زوّدي بس لو بشرتك مرتاحة. |
| exfoliators | mild formulas — not a strong nightly peel | Strong daily peeling can bother skin. | صيغ لطيفة مش مقشّرة بقوة كل ليلة | التقشير اليومي القوي ممكن يضايق. |
| moisturizers_barrier | moisturizer with ceramides or panthenol | Supports a soft, comfortable skin feel. | مرطب فيه سيراميدات أو بانثينول | بيدعم إحساس نعومة البشرة. |
| moisturizers_barrier | moisturizer layered after serum | Helps lock in hydration. | طبقة مرطب بعد السيروم | بيحبس الترطيب أحسن. |
| sun_care | broad-spectrum sunscreen | Covers UVA and UVB as labeled on pack. | واقي شمس واسع الطيف | يغطي UVA و UVB حسب المكتوب على العبوة. |
| sun_care | a texture you will actually wear daily | Consistency matters more than a heavy feel. | قوام ترتاحي بيه كل يوم | الاستمرار أهم من القوام التقيل. |
| sun_care | reapply outdoors during the day | Follow the on-pack directions. | إعادة وضع في النهار لو هتكوني برّه | حسب تعليمات العبوة. |
| eye_care | light texture around the eyes | This area is thinner than the rest of the face. | قوام خفيف حول العين | المنطقة دي أرق من باقي الوجه. |
| eye_care | without strong fragrance | Fragrance can bother the eye area. | من غير عطور قوية | العطور ممكن تهيّج حوالين العين. |
| masks_extras | hydrating mask once or twice a week | Not every night. | ماسك مرطّب مرة أو مرتين في الأسبوع | مش كل ليلة. |
| masks_extras | rinse well after the mask | So leftover product does not linger. | اشطفي كويس بعد الماسك | عشان مفيش بقايا تهيّج. |
| general | clear on-pack ingredients | So you can scan before using. | مكوّنات واضحة على العبوة | عشان تقدري تفحصيها قبل الاستخدام. |
| general | a texture that feels comfortable | Without a heavy or tight feel. | قوام مريح على بشرتك | من غير إحساس ثقل أو شد زيادة. |

## PROMPT 46C — duration choices (`_duration_days`)

| Course type | Condition | Days | Weeks (approx) |
|-------------|-----------|------|----------------|
| maintenance | always | 28 | 4 |
| care | score ≤ 5.0 or ≥ 3 findings | 56 | 8 |
| care | otherwise | 42 | 6 |

Weekly outline always ends with a re-scan week; mid-course comfort check-in; strong categories (`serums_treatments`, `exfoliators`) never share an intro week (spacing week inserted).

## PROMPT 46C/46D — duration choices

| Course type | Condition | Weeks | Days |
|-------------|-----------|-------|------|
| default target | always | 8 | 56 |
| extended | sequence needs more (intro+hold per category, comfort, spacing) | up to 12 | weeks×7 |
| never | silently drop a category to fit 8 | — | — |

Weekly outline: adapt → (intro + hold)×each category → comfort after 2nd category → pad if needed → re-scan. Strong categories spaced via categories_conflict.

## PROMPT 46D — concern-specific look_for (_CONCERN_EXTRA)

See lib/services/ingredient_guidance.py _CONCERN_EXTRA for dullness/acne/dryness/redness/sensitivity/dark_circles/fine_lines/pigmentation bullets (plain language, no brands, no medical claims).

## PROMPT 46D — sun_care SPF wording

- SPF 30 or higher and broad-spectrum / UVA: standard dermatology guidance, expert to confirm.
- why: UV exposure is a main driver of dark spots and a dull look.
- Rinse-off cleansers exclude leave_on ingredient bullets (ceramides/HA).

## PROMPT 46E — applicability tags + concept uniqueness + Arabic fixes

### Changed / new skin×category bullets (`_SKIN_CAT_BULLETS`)

Plain language; no brand names; no medical claims; no «آمن» / "safe". Each bullet is tagged with categories + product_use (leave_on / rinse_off / *). Listed for expert review; full table in `docs/GUIDANCE_BULLETS.md`.

| concept | categories | skin | use | EN | AR |
|---------|------------|------|-----|----|----|
| cleanser_gel_foam | cleansers_removers | oily | rinse_off | gel or foaming texture that rinses clean but is not harsh | قوام جل أو رغوي ينضّف كويس من غير قسوة |
| sunscreen_fluid | sun_care | oily | leave_on | light gel or fluid texture | قوام جل أو فلويد خفيف |
| mask_light_clay | masks_extras | oily | leave_on | occasional gentle clay-style mask | ماسك طيني لطيف من وقت للتاني |
| cleanser_creamy | cleansers_removers | dry | rinse_off | creamy cleanser that does not strip | غسول كريمي مش منشّف |
| sunscreen_creamy | sun_care | dry | leave_on | creamy, comfortable texture | قوام كريمي مريح |
| eye_richer | eye_care | dry | leave_on | richer cream texture around the eyes | قوام كريمي أغنى حول العين |
| sunscreen_sensitive | sun_care | sensitive | leave_on | formula made for sensitive skin | صيغة مناسبة للبشرة الحساسة |
| exfoliant_mild_sensitive | exfoliators | sensitive | leave_on | mild formula, patch-test first | صيغة لطيفة مع اختبار بقعة أولًا |
| cleanser_simple_sensitive | cleansers_removers | sensitive | rinse_off | simple mild cleanser | غسول بسيط ولطيف |
| sunscreen_daily_habit | sun_care | normal | leave_on | daily sunscreen in a texture you will wear | واقي شمس يومي بقوام ترتاحي بيه |

### Retagged (no longer leak across unfit categories)

- niacinamide / light humectants / gel lotion: leave_on only (serums, moisturizers, toners; gel lotion also sun_care) — NOT cleansers / eye_care / masks for "pores and shine".
- ceramides / HA-glycerin: leave_on moisturizers, serums, toners (+ eye_care for HA); NOT cleansers.
- balanced-texture moisturizer / simple steady hydration: moisturizers (+ serums/toners for hydration) only.
- fragrance_free: shared concept; "fragrance-free / no parfum" (priority 30) replaces weaker "without strong fragrance" / "when possible" within one look_for.

### Arabic string fixes

| Was | Now |
|-----|-----|
| السرفكتانت القوي… | المنظفات القوية ممكن تنشّف زيادة. |
| المنطقة دي أرفع… | المنطقة دي أرق… |
| مظهر الباهتة | بهتان البشرة |
| التعرّض لـ UV | التعرّض للأشعة فوق البنفسجية (UV) |

### Labels (H4)

Prefix: «التركيز:» / "Focus:" (was «الهدف:» / "Goal:"). Concern labels exactly as `data/display_labels.json` (breakouts / even tone / skin glow / dryness / shine control / …).

### Weekly outline

No filler pad weeks — short sequences use real consistency weeks (sunscreen every day, one new product at a time). Hold weeks only after the category was introduced.

### Docs

- `docs/GUIDANCE_MATRIX.md` regenerated (header PROMPT 46E) + freshness test.
- `docs/GUIDANCE_BULLETS.md` expert table + freshness test.

## PROMPT 46F — expert gate + catalog clean-up

- Every bullet has 	ier: standard | expert_gated.
- Env GUIDANCE_EXPERT_GATED_ENABLED (default alse) omits expert_gated from scan / course / chat.
- Retinoid only on serums_treatments, with pregnancy/nursing safety line in the bullet text.
- BHA/BPO not offered for sensitive; pigmentation vit-C/niacinamide only on serums (not sun_care).
- Concept slugs: ^[a-z0-9_]{1,40}$; one row per (concept, category, skin, concern).
- Docs: GUIDANCE_BULLETS.md uses 	ier + eview_priority (expert_gated first).

## PROMPT 50B � never-empty scan (identity_only + partial list)

| Key | Where | What needs review |
|-----|-------|-------------------|
| scan.identity_only_notice | `main.py` `_identity_only_notice` | ar/en copy when product ID known but no INCI |
| scan.partial_list_notice | `main.py` `_partial_list_notice` | ar/en copy when list is incomplete |
| scan.min_ingredients_for_verdict | `lib/services/scan_ingredient_policy.py` `MIN_INGREDIENTS_FOR_VERDICT` | Threshold (=12). OBF retail samples 14�36 (median ~23); live name_lookup shorts were 3�10. Confirm with pharmacist before launch. |
| scan.obf_odbl_attribution | `scan_ingredient_policy.OBF_ATTRIBUTION` + report notice | **Legal check required:** Open Beauty Facts is ODbL � attribution line is shown when OBF data is used; confirm licence / share-alike obligations before launch. |
