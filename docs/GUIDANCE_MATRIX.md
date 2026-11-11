# Guidance matrix (PROMPT 46E)

Generated from `guidance_for_category` — review wording before shipping.
Run `python scripts/regen_guidance_matrix.py` after changing guidance data.

## Language: en

### cleansers_removers × oily (en)

- **why:** Lifts dirt and oil without leaving skin feeling tight.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - gel or foaming texture that rinses clean but is not harsh — Clears shine without leaving a tight feel. `cleanser_gel_foam`
  - gentle cleanser — Lifts dirt and oil without leaving skin feeling tight. `gentle_cleanser`
  - creamy or gentle gel cleanser — Cleanses while keeping skin comfortable. `cleanser_texture`
  - without harsh sulfates if skin feels dry — Strong cleansers can leave skin feeling stripped. `no_harsh_sulfates`

### cleansers_removers × dry (en)

- **why:** Lifts dirt and oil without leaving skin feeling tight.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - creamy cleanser that does not strip — Cleanses while easing that tight feel. `cleanser_creamy`
  - gentle cleanser — Lifts dirt and oil without leaving skin feeling tight. `gentle_cleanser`
  - creamy or gentle gel cleanser — Cleanses while keeping skin comfortable. `cleanser_texture`
  - without harsh sulfates if skin feels dry — Strong cleansers can leave skin feeling stripped. `no_harsh_sulfates`

### cleansers_removers × combination (en)

- **why:** Lifts dirt and oil without leaving skin feeling tight.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free`
  - gentle cleanser — Lifts dirt and oil without leaving skin feeling tight. `gentle_cleanser`
  - creamy or gentle gel cleanser — Cleanses while keeping skin comfortable. `cleanser_texture`
  - without harsh sulfates if skin feels dry — Strong cleansers can leave skin feeling stripped. `no_harsh_sulfates`

### cleansers_removers × normal (en)

- **why:** Lifts dirt and oil without leaving skin feeling tight.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - gentle cleanser — Lifts dirt and oil without leaving skin feeling tight. `gentle_cleanser`
  - creamy or gentle gel cleanser — Cleanses while keeping skin comfortable. `cleanser_texture`
  - without harsh sulfates if skin feels dry — Strong cleansers can leave skin feeling stripped. `no_harsh_sulfates`
  - relatively short ingredient lists — Easier to track what suits you. `short_list`

### cleansers_removers × sensitive (en)

- **why:** Lifts dirt and oil without leaving skin feeling tight.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free`
  - simple mild cleanser — Cleanses calmly without extra irritants. `cleanser_simple_sensitive`
  - gentle cleanser — Lifts dirt and oil without leaving skin feeling tight. `gentle_cleanser`
  - creamy or gentle gel cleanser — Cleanses while keeping skin comfortable. `cleanser_texture`
  - without harsh sulfates if skin feels dry — Strong cleansers can leave skin feeling stripped. `no_harsh_sulfates`

### cleansers_removers × unknown (en)

- **why:** Lifts dirt and oil without leaving skin feeling tight.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free`
  - gentle cleanser — Lifts dirt and oil without leaving skin feeling tight. `gentle_cleanser`
  - creamy or gentle gel cleanser — Cleanses while keeping skin comfortable. `cleanser_texture`
  - without harsh sulfates if skin feels dry — Strong cleansers can leave skin feeling stripped. `no_harsh_sulfates`
  - a clear on-pack ingredient list — So you can scan it before buying. `clear_on_pack`

### toners_mists × oily (en)

- **why:** Adds a light hydration step after cleansing without harsh alcohol.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - simple hydrating toner — Adds a light hydration step after cleansing without harsh alcohol. `toner_hydrating`
  - toner with humectants like glycerin — Hydrates without a sticky finish. `toner_humectant`
  - calming mist as needed — Not a substitute for moisturizer. `calming_mist`
  - niacinamide — Helps with the look of pores and shine feel. `niacinamide_shine`
  - light humectants like glycerin — Hydration without a heavy feel. `humectant_light`

### toners_mists × dry (en)

- **why:** Adds a light hydration step after cleansing without harsh alcohol.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - ceramides — Support a comfortable, moisturized skin feel. `ceramides`
  - hyaluronic acid / glycerin — Draws moisture to the surface layers. `ha_glycerin`
  - simple hydrating toner — Adds a light hydration step after cleansing without harsh alcohol. `toner_hydrating`
  - toner with humectants like glycerin — Hydrates without a sticky finish. `toner_humectant`
  - calming mist as needed — Not a substitute for moisturizer. `calming_mist`

### toners_mists × combination (en)

- **why:** Adds a light hydration step after cleansing without harsh alcohol.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free`
  - simple hydrating toner — Adds a light hydration step after cleansing without harsh alcohol. `toner_hydrating`
  - toner with humectants like glycerin — Hydrates without a sticky finish. `toner_humectant`
  - calming mist as needed — Not a substitute for moisturizer. `calming_mist`
  - glycerin / panthenol — Gentle all-day hydration feel. `glycerin_panthenol`

### toners_mists × normal (en)

- **why:** Adds a light hydration step after cleansing without harsh alcohol.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - simple hydrating toner — Adds a light hydration step after cleansing without harsh alcohol. `toner_hydrating`
  - toner with humectants like glycerin — Hydrates without a sticky finish. `toner_humectant`
  - calming mist as needed — Not a substitute for moisturizer. `calming_mist`
  - simple steady hydration — A calm routine without extra complexity. `hydration_simple`
  - glycerin or hyaluronic acid — Straightforward daily hydration. `ha_glycerin_normal`

### toners_mists × sensitive (en)

- **why:** Adds a light hydration step after cleansing without harsh alcohol.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free`
  - ceramides or panthenol — A calmer, softer skin feel. `ceramides`
  - simple hydrating toner — Adds a light hydration step after cleansing without harsh alcohol. `toner_hydrating`
  - toner with humectants like glycerin — Hydrates without a sticky finish. `toner_humectant`
  - calming mist as needed — Not a substitute for moisturizer. `calming_mist`

### toners_mists × unknown (en)

- **why:** Adds a light hydration step after cleansing without harsh alcohol.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free`
  - simple hydrating toner — Adds a light hydration step after cleansing without harsh alcohol. `toner_hydrating`
  - toner with humectants like glycerin — Hydrates without a sticky finish. `toner_humectant`
  - calming mist as needed — Not a substitute for moisturizer. `calming_mist`
  - hydration suited to your skin — Pick a texture that feels comfortable on you. `hydration_suited`

### serums_treatments × oily (en)

- **why:** A gentle start lowers the chance of irritation with a new active.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - serum actives started gently — A gentle start lowers the chance of irritation with a new active. `serum_gentle_start`
  - one new serum at a time — So you can tell what suits you. `one_serum`
  - gentle evening starts — Evenings are calmer if you feel a mild warmth. `evening_start`
  - niacinamide — Helps with the look of pores and shine feel. `niacinamide_shine`
  - light humectants like glycerin — Hydration without a heavy feel. `humectant_light`

### serums_treatments × dry (en)

- **why:** A gentle start lowers the chance of irritation with a new active.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - ceramides — Support a comfortable, moisturized skin feel. `ceramides`
  - hyaluronic acid / glycerin — Draws moisture to the surface layers. `ha_glycerin`
  - serum actives started gently — A gentle start lowers the chance of irritation with a new active. `serum_gentle_start`
  - one new serum at a time — So you can tell what suits you. `one_serum`
  - gentle evening starts — Evenings are calmer if you feel a mild warmth. `evening_start`

### serums_treatments × combination (en)

- **why:** A gentle start lowers the chance of irritation with a new active.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free`
  - serum actives started gently — A gentle start lowers the chance of irritation with a new active. `serum_gentle_start`
  - one new serum at a time — So you can tell what suits you. `one_serum`
  - gentle evening starts — Evenings are calmer if you feel a mild warmth. `evening_start`
  - niacinamide — Often suits mixed oily and dry areas. `niacinamide_mixed`

### serums_treatments × normal (en)

- **why:** A gentle start lowers the chance of irritation with a new active.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - serum actives started gently — A gentle start lowers the chance of irritation with a new active. `serum_gentle_start`
  - one new serum at a time — So you can tell what suits you. `one_serum`
  - gentle evening starts — Evenings are calmer if you feel a mild warmth. `evening_start`
  - simple steady hydration — A calm routine without extra complexity. `hydration_simple`
  - glycerin or hyaluronic acid — Straightforward daily hydration. `ha_glycerin_normal`

### serums_treatments × sensitive (en)

- **why:** A gentle start lowers the chance of irritation with a new active.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free`
  - ceramides or panthenol — A calmer, softer skin feel. `ceramides`
  - patch-test first — Try a small area before full use. `patch_test`
  - serum actives started gently — A gentle start lowers the chance of irritation with a new active. `serum_gentle_start`
  - one new serum at a time — So you can tell what suits you. `one_serum`

### serums_treatments × unknown (en)

- **why:** A gentle start lowers the chance of irritation with a new active.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free`
  - serum actives started gently — A gentle start lowers the chance of irritation with a new active. `serum_gentle_start`
  - one new serum at a time — So you can tell what suits you. `one_serum`
  - gentle evening starts — Evenings are calmer if you feel a mild warmth. `evening_start`
  - hydration suited to your skin — Pick a texture that feels comfortable on you. `hydration_suited`

### exfoliators × oily (en)

- **why:** Spaced refining helps smoother feel without overworking skin.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - gentle exfoliation — not necessarily daily — Spaced refining helps smoother feel without overworking skin. `exfoliate_spaced`
  - exfoliate about twice a week to start — Increase only if skin stays comfortable. `exfoliate_twice`
  - mild formulas — not a strong nightly peel — Strong daily peeling can bother skin. `mild_exfoliant`
  - clear on-pack ingredients — So you can scan before using. `general_floor_0`

### exfoliators × dry (en)

- **why:** Spaced refining helps smoother feel without overworking skin.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - gentle exfoliation — not necessarily daily — Spaced refining helps smoother feel without overworking skin. `exfoliate_spaced`
  - exfoliate about twice a week to start — Increase only if skin stays comfortable. `exfoliate_twice`
  - mild formulas — not a strong nightly peel — Strong daily peeling can bother skin. `mild_exfoliant`
  - clear on-pack ingredients — So you can scan before using. `general_floor_0`

### exfoliators × combination (en)

- **why:** Spaced refining helps smoother feel without overworking skin.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free`
  - gentle exfoliation — not necessarily daily — Spaced refining helps smoother feel without overworking skin. `exfoliate_spaced`
  - exfoliate about twice a week to start — Increase only if skin stays comfortable. `exfoliate_twice`
  - mild formulas — not a strong nightly peel — Strong daily peeling can bother skin. `mild_exfoliant`

### exfoliators × normal (en)

- **why:** Spaced refining helps smoother feel without overworking skin.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - gentle exfoliation — not necessarily daily — Spaced refining helps smoother feel without overworking skin. `exfoliate_spaced`
  - exfoliate about twice a week to start — Increase only if skin stays comfortable. `exfoliate_twice`
  - mild formulas — not a strong nightly peel — Strong daily peeling can bother skin. `mild_exfoliant`
  - relatively short ingredient lists — Easier to track what suits you. `short_list`

### exfoliators × sensitive (en)

- **why:** Spaced refining helps smoother feel without overworking skin.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free`
  - mild formula, patch-test first — A mild pace suits skin that reacts easily. `exfoliant_mild_sensitive`
  - patch-test first — Try a small area before full use. `patch_test`
  - gentle exfoliation — not necessarily daily — Spaced refining helps smoother feel without overworking skin. `exfoliate_spaced`
  - exfoliate about twice a week to start — Increase only if skin stays comfortable. `exfoliate_twice`

### exfoliators × unknown (en)

- **why:** Spaced refining helps smoother feel without overworking skin.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free`
  - gentle exfoliation — not necessarily daily — Spaced refining helps smoother feel without overworking skin. `exfoliate_spaced`
  - exfoliate about twice a week to start — Increase only if skin stays comfortable. `exfoliate_twice`
  - mild formulas — not a strong nightly peel — Strong daily peeling can bother skin. `mild_exfoliant`
  - a clear on-pack ingredient list — So you can scan it before buying. `clear_on_pack`

### moisturizers_barrier × oily (en)

- **why:** Hydrates the surface and eases tightness through the day.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - moisturizer with ceramides or panthenol — Supports a soft, comfortable skin feel. `ceramides`
  - moisturizer matched to your skin — Hydrates the surface and eases tightness through the day. `moisturizer_match`
  - moisturizer layered after serum — Helps lock in hydration. `layer_after_serum`
  - niacinamide — Helps with the look of pores and shine feel. `niacinamide_shine`
  - light humectants like glycerin — Hydration without a heavy feel. `humectant_light`

### moisturizers_barrier × dry (en)

- **why:** Hydrates the surface and eases tightness through the day.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - moisturizer with ceramides or panthenol — Supports a soft, comfortable skin feel. `ceramides`
  - hyaluronic acid / glycerin — Draws moisture to the surface layers. `ha_glycerin`
  - cream or balm textures — Helps hold moisture on dry skin. `texture_cream_balm`
  - moisturizer matched to your skin — Hydrates the surface and eases tightness through the day. `moisturizer_match`
  - moisturizer layered after serum — Helps lock in hydration. `layer_after_serum`

### moisturizers_barrier × combination (en)

- **why:** Hydrates the surface and eases tightness through the day.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free`
  - moisturizer with ceramides or panthenol — Supports a soft, comfortable skin feel. `ceramides`
  - balanced-texture moisturizer — Neither too heavy nor too thin. `moisturizer_balanced`
  - moisturizer matched to your skin — Hydrates the surface and eases tightness through the day. `moisturizer_match`
  - moisturizer layered after serum — Helps lock in hydration. `layer_after_serum`

### moisturizers_barrier × normal (en)

- **why:** Hydrates the surface and eases tightness through the day.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - moisturizer with ceramides or panthenol — Supports a soft, comfortable skin feel. `ceramides`
  - moisturizer matched to your skin — Hydrates the surface and eases tightness through the day. `moisturizer_match`
  - moisturizer layered after serum — Helps lock in hydration. `layer_after_serum`
  - simple steady hydration — A calm routine without extra complexity. `hydration_simple`
  - glycerin or hyaluronic acid — Straightforward daily hydration. `ha_glycerin_normal`

### moisturizers_barrier × sensitive (en)

- **why:** Hydrates the surface and eases tightness through the day.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free`
  - moisturizer with ceramides or panthenol — Supports a soft, comfortable skin feel. `ceramides`
  - patch-test first — Try a small area before full use. `patch_test`
  - moisturizer matched to your skin — Hydrates the surface and eases tightness through the day. `moisturizer_match`
  - moisturizer layered after serum — Helps lock in hydration. `layer_after_serum`

### moisturizers_barrier × unknown (en)

- **why:** Hydrates the surface and eases tightness through the day.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free`
  - moisturizer with ceramides or panthenol — Supports a soft, comfortable skin feel. `ceramides`
  - moisturizer matched to your skin — Hydrates the surface and eases tightness through the day. `moisturizer_match`
  - moisturizer layered after serum — Helps lock in hydration. `layer_after_serum`
  - hydration suited to your skin — Pick a texture that feels comfortable on you. `hydration_suited`

### sun_care × oily (en)

- **why:** UV exposure is a main driver of dark spots and skin dullness.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - daily sunscreen SPF 30 or higher — UV exposure is a main driver of dark spots and skin dullness. `spf30`
  - broad-spectrum sunscreen with UVA protection — Covers UVA and UVB as labeled on pack. `broad_spectrum`
  - light gel or fluid texture — Easier to wear daily without a heavy feel. `sunscreen_fluid`
  - a texture you will actually wear daily — Consistency matters more than a heavy feel. `texture_daily`
  - reapply outdoors during the day — Follow the on-pack directions. `reapply_outdoors`

### sun_care × dry (en)

- **why:** UV exposure is a main driver of dark spots and skin dullness.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - daily sunscreen SPF 30 or higher — UV exposure is a main driver of dark spots and skin dullness. `spf30`
  - broad-spectrum sunscreen with UVA protection — Covers UVA and UVB as labeled on pack. `broad_spectrum`
  - creamy, comfortable texture — Less likely to feel drying after use. `sunscreen_creamy`
  - a texture you will actually wear daily — Consistency matters more than a heavy feel. `texture_daily`
  - reapply outdoors during the day — Follow the on-pack directions. `reapply_outdoors`

### sun_care × combination (en)

- **why:** UV exposure is a main driver of dark spots and skin dullness.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - daily sunscreen SPF 30 or higher — UV exposure is a main driver of dark spots and skin dullness. `spf30`
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free`
  - broad-spectrum sunscreen with UVA protection — Covers UVA and UVB as labeled on pack. `broad_spectrum`
  - a texture you will actually wear daily — Consistency matters more than a heavy feel. `texture_daily`
  - reapply outdoors during the day — Follow the on-pack directions. `reapply_outdoors`

### sun_care × normal (en)

- **why:** UV exposure is a main driver of dark spots and skin dullness.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - daily sunscreen SPF 30 or higher — UV exposure is a main driver of dark spots and skin dullness. `spf30`
  - broad-spectrum sunscreen with UVA protection — Covers UVA and UVB as labeled on pack. `broad_spectrum`
  - a texture you will actually wear daily — Consistency matters more than a heavy feel. `texture_daily`
  - reapply outdoors during the day — Follow the on-pack directions. `reapply_outdoors`
  - daily sunscreen in a texture you will wear — Consistency matters more than a heavy feel. `sunscreen_daily_habit`

### sun_care × sensitive (en)

- **why:** UV exposure is a main driver of dark spots and skin dullness.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free`
  - daily sunscreen SPF 30 or higher — UV exposure is a main driver of dark spots and skin dullness. `spf30`
  - broad-spectrum sunscreen with UVA protection — Covers UVA and UVB as labeled on pack. `broad_spectrum`
  - formula made for sensitive skin — Less likely to bother skin with daily wear. `sunscreen_sensitive`
  - patch-test first — Try a small area before full use. `patch_test`

### sun_care × unknown (en)

- **why:** UV exposure is a main driver of dark spots and skin dullness.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - daily sunscreen SPF 30 or higher — UV exposure is a main driver of dark spots and skin dullness. `spf30`
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free`
  - broad-spectrum sunscreen with UVA protection — Covers UVA and UVB as labeled on pack. `broad_spectrum`
  - a texture you will actually wear daily — Consistency matters more than a heavy feel. `texture_daily`
  - reapply outdoors during the day — Follow the on-pack directions. `reapply_outdoors`

### eye_care × oily (en)

- **why:** This thinner area stays calmer with gentle, low-scent formulas.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - gentle eye cream without strong fragrance — This thinner area stays calmer with gentle, low-scent formulas. `eye_cream_gentle`
  - light texture around the eyes — This area is thinner than the rest of the face. `eye_texture_light`
  - without strong fragrance — Fragrance can bother the eye area. `fragrance_free`
  - clear on-pack ingredients — So you can scan before using. `general_floor_0`

### eye_care × dry (en)

- **why:** This thinner area stays calmer with gentle, low-scent formulas.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - hyaluronic acid / glycerin — Draws moisture to the surface layers. `ha_glycerin`
  - richer cream texture around the eyes — Hydrates the thinner area without a strong scent. `eye_richer`
  - gentle eye cream without strong fragrance — This thinner area stays calmer with gentle, low-scent formulas. `eye_cream_gentle`
  - light texture around the eyes — This area is thinner than the rest of the face. `eye_texture_light`
  - without strong fragrance — Fragrance can bother the eye area. `fragrance_free`

### eye_care × combination (en)

- **why:** This thinner area stays calmer with gentle, low-scent formulas.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free`
  - gentle eye cream without strong fragrance — This thinner area stays calmer with gentle, low-scent formulas. `eye_cream_gentle`
  - light texture around the eyes — This area is thinner than the rest of the face. `eye_texture_light`
  - clear on-pack ingredients — So you can scan before using. `general_floor_0`

### eye_care × normal (en)

- **why:** This thinner area stays calmer with gentle, low-scent formulas.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - gentle eye cream without strong fragrance — This thinner area stays calmer with gentle, low-scent formulas. `eye_cream_gentle`
  - light texture around the eyes — This area is thinner than the rest of the face. `eye_texture_light`
  - without strong fragrance — Fragrance can bother the eye area. `fragrance_free`
  - relatively short ingredient lists — Easier to track what suits you. `short_list`

### eye_care × sensitive (en)

- **why:** This thinner area stays calmer with gentle, low-scent formulas.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free`
  - patch-test first — Try a small area before full use. `patch_test`
  - gentle eye cream without strong fragrance — This thinner area stays calmer with gentle, low-scent formulas. `eye_cream_gentle`
  - light texture around the eyes — This area is thinner than the rest of the face. `eye_texture_light`

### eye_care × unknown (en)

- **why:** This thinner area stays calmer with gentle, low-scent formulas.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free`
  - gentle eye cream without strong fragrance — This thinner area stays calmer with gentle, low-scent formulas. `eye_cream_gentle`
  - light texture around the eyes — This area is thinner than the rest of the face. `eye_texture_light`
  - a clear on-pack ingredient list — So you can scan it before buying. `clear_on_pack`

### masks_extras × oily (en)

- **why:** Supports daily care on rest days without replacing it.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - occasional hydrating or calming mask — Supports daily care on rest days without replacing it. `mask_occasional`
  - hydrating mask once or twice a week — Not every night. `mask_weekly`
  - rinse well after the mask — So leftover product does not linger. `rinse_mask`
  - occasional gentle clay-style mask — For balance without over-drying. `mask_light_clay`

### masks_extras × dry (en)

- **why:** Supports daily care on rest days without replacing it.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - occasional hydrating or calming mask — Supports daily care on rest days without replacing it. `mask_occasional`
  - hydrating mask once or twice a week — Not every night. `mask_weekly`
  - rinse well after the mask — So leftover product does not linger. `rinse_mask`
  - clear on-pack ingredients — So you can scan before using. `general_floor_0`

### masks_extras × combination (en)

- **why:** Supports daily care on rest days without replacing it.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free`
  - occasional hydrating or calming mask — Supports daily care on rest days without replacing it. `mask_occasional`
  - hydrating mask once or twice a week — Not every night. `mask_weekly`
  - rinse well after the mask — So leftover product does not linger. `rinse_mask`

### masks_extras × normal (en)

- **why:** Supports daily care on rest days without replacing it.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - occasional hydrating or calming mask — Supports daily care on rest days without replacing it. `mask_occasional`
  - hydrating mask once or twice a week — Not every night. `mask_weekly`
  - rinse well after the mask — So leftover product does not linger. `rinse_mask`
  - relatively short ingredient lists — Easier to track what suits you. `short_list`

### masks_extras × sensitive (en)

- **why:** Supports daily care on rest days without replacing it.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free`
  - patch-test first — Try a small area before full use. `patch_test`
  - occasional hydrating or calming mask — Supports daily care on rest days without replacing it. `mask_occasional`
  - hydrating mask once or twice a week — Not every night. `mask_weekly`
  - rinse well after the mask — So leftover product does not linger. `rinse_mask`

### masks_extras × unknown (en)

- **why:** Supports daily care on rest days without replacing it.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free`
  - occasional hydrating or calming mask — Supports daily care on rest days without replacing it. `mask_occasional`
  - hydrating mask once or twice a week — Not every night. `mask_weekly`
  - rinse well after the mask — So leftover product does not linger. `rinse_mask`
  - a clear on-pack ingredient list — So you can scan it before buying. `clear_on_pack`

## Language: ar

### cleansers_removers × oily (ar)

- **why:** بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - قوام جل أو رغوي ينضّف كويس من غير قسوة — ينضّف اللمعان من غير ما يسيّب شد. `cleanser_gel_foam`
  - غسول لطيف — بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة. `gentle_cleanser`
  - غسول كريمي أو جل لطيف — ينضّف وبيرطب إحساس البشرة في نفس الوقت. `cleanser_texture`
  - من غير كبريتات قاسية لو بشرتك ناشفة — المنظفات القوية ممكن تنشّف زيادة. `no_harsh_sulfates`

### cleansers_removers × dry (ar)

- **why:** بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - غسول كريمي مش منشّف — ينضّف وبيريح الإحساس بالشد. `cleanser_creamy`
  - غسول لطيف — بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة. `gentle_cleanser`
  - غسول كريمي أو جل لطيف — ينضّف وبيرطب إحساس البشرة في نفس الوقت. `cleanser_texture`
  - من غير كبريتات قاسية لو بشرتك ناشفة — المنظفات القوية ممكن تنشّف زيادة. `no_harsh_sulfates`

### cleansers_removers × combination (ar)

- **why:** بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free`
  - غسول لطيف — بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة. `gentle_cleanser`
  - غسول كريمي أو جل لطيف — ينضّف وبيرطب إحساس البشرة في نفس الوقت. `cleanser_texture`
  - من غير كبريتات قاسية لو بشرتك ناشفة — المنظفات القوية ممكن تنشّف زيادة. `no_harsh_sulfates`

### cleansers_removers × normal (ar)

- **why:** بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - غسول لطيف — بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة. `gentle_cleanser`
  - غسول كريمي أو جل لطيف — ينضّف وبيرطب إحساس البشرة في نفس الوقت. `cleanser_texture`
  - من غير كبريتات قاسية لو بشرتك ناشفة — المنظفات القوية ممكن تنشّف زيادة. `no_harsh_sulfates`
  - قائمة مكوّنات قصيرة نسبيًا — أسهل تتابعي اللي بيناسبك. `short_list`

### cleansers_removers × sensitive (ar)

- **why:** بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free`
  - غسول بسيط ولطيف — ينضّف بهدوء من غير مهيجات زيادة. `cleanser_simple_sensitive`
  - غسول لطيف — بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة. `gentle_cleanser`
  - غسول كريمي أو جل لطيف — ينضّف وبيرطب إحساس البشرة في نفس الوقت. `cleanser_texture`
  - من غير كبريتات قاسية لو بشرتك ناشفة — المنظفات القوية ممكن تنشّف زيادة. `no_harsh_sulfates`

### cleansers_removers × unknown (ar)

- **why:** بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free`
  - غسول لطيف — بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة. `gentle_cleanser`
  - غسول كريمي أو جل لطيف — ينضّف وبيرطب إحساس البشرة في نفس الوقت. `cleanser_texture`
  - من غير كبريتات قاسية لو بشرتك ناشفة — المنظفات القوية ممكن تنشّف زيادة. `no_harsh_sulfates`
  - قائمة مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الشراء. `clear_on_pack`

### toners_mists × oily (ar)

- **why:** بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - تونر مرطّب بسيط — بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد. `toner_hydrating`
  - تونر فيه مرطبات زي الجليسرين — بيرطّب من غير ما يلمّع زيادة. `toner_humectant`
  - رذاذ مهدّئ للاستخدام حسب الحاجة — مش بديل عن المرطب. `calming_mist`
  - نياسيناميد — بيساعد على مظهر المسام وتنظيم الإحساس باللمعان. `niacinamide_shine`
  - مرطبات خفيفة زي الجليسرين — ترطيب من غير قوام تقيل. `humectant_light`

### toners_mists × dry (ar)

- **why:** بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - سيراميدات — بتدعم إحساس نعومة البشرة بالترطيب. `ceramides`
  - هيالورونيك أسيد / جليسرين — يسحب الرطوبة للطبقة السطحية. `ha_glycerin`
  - تونر مرطّب بسيط — بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد. `toner_hydrating`
  - تونر فيه مرطبات زي الجليسرين — بيرطّب من غير ما يلمّع زيادة. `toner_humectant`
  - رذاذ مهدّئ للاستخدام حسب الحاجة — مش بديل عن المرطب. `calming_mist`

### toners_mists × combination (ar)

- **why:** بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free`
  - تونر مرطّب بسيط — بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد. `toner_hydrating`
  - تونر فيه مرطبات زي الجليسرين — بيرطّب من غير ما يلمّع زيادة. `toner_humectant`
  - رذاذ مهدّئ للاستخدام حسب الحاجة — مش بديل عن المرطب. `calming_mist`
  - جليسرين / بانثينول — ترطيب لطيف على طول اليوم. `glycerin_panthenol`

### toners_mists × normal (ar)

- **why:** بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - تونر مرطّب بسيط — بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد. `toner_hydrating`
  - تونر فيه مرطبات زي الجليسرين — بيرطّب من غير ما يلمّع زيادة. `toner_humectant`
  - رذاذ مهدّئ للاستخدام حسب الحاجة — مش بديل عن المرطب. `calming_mist`
  - ترطيب بسيط ثابت — روتين هادي من غير تعقيد. `hydration_simple`
  - جليسرين أو هيالورونيك — ترطيب يومي واضح. `ha_glycerin_normal`

### toners_mists × sensitive (ar)

- **why:** بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free`
  - سيراميدات أو بانثينول — إحساس بهدوء ونعومة. `ceramides`
  - تونر مرطّب بسيط — بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد. `toner_hydrating`
  - تونر فيه مرطبات زي الجليسرين — بيرطّب من غير ما يلمّع زيادة. `toner_humectant`
  - رذاذ مهدّئ للاستخدام حسب الحاجة — مش بديل عن المرطب. `calming_mist`

### toners_mists × unknown (ar)

- **why:** بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free`
  - تونر مرطّب بسيط — بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد. `toner_hydrating`
  - تونر فيه مرطبات زي الجليسرين — بيرطّب من غير ما يلمّع زيادة. `toner_humectant`
  - رذاذ مهدّئ للاستخدام حسب الحاجة — مش بديل عن المرطب. `calming_mist`
  - ترطيب مناسب لنوع بشرتك — اختاري قوام مريح ليكي. `hydration_suited`

### serums_treatments × oily (ar)

- **why:** البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - سيروم بتركيز هادي في البداية — البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد. `serum_gentle_start`
  - سيروم واحد جديد في المرة — عشان تعرفي إيه اللي ناسبك. `one_serum`
  - بدايات هادية بالليل — الليل أهدى لو في إحساس دفء خفيف. `evening_start`
  - نياسيناميد — بيساعد على مظهر المسام وتنظيم الإحساس باللمعان. `niacinamide_shine`
  - مرطبات خفيفة زي الجليسرين — ترطيب من غير قوام تقيل. `humectant_light`

### serums_treatments × dry (ar)

- **why:** البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - سيراميدات — بتدعم إحساس نعومة البشرة بالترطيب. `ceramides`
  - هيالورونيك أسيد / جليسرين — يسحب الرطوبة للطبقة السطحية. `ha_glycerin`
  - سيروم بتركيز هادي في البداية — البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد. `serum_gentle_start`
  - سيروم واحد جديد في المرة — عشان تعرفي إيه اللي ناسبك. `one_serum`
  - بدايات هادية بالليل — الليل أهدى لو في إحساس دفء خفيف. `evening_start`

### serums_treatments × combination (ar)

- **why:** البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free`
  - سيروم بتركيز هادي في البداية — البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد. `serum_gentle_start`
  - سيروم واحد جديد في المرة — عشان تعرفي إيه اللي ناسبك. `one_serum`
  - بدايات هادية بالليل — الليل أهدى لو في إحساس دفء خفيف. `evening_start`
  - نياسيناميد — مناسب لمناطق الدهنية والجافة مع بعض. `niacinamide_mixed`

### serums_treatments × normal (ar)

- **why:** البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - سيروم بتركيز هادي في البداية — البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد. `serum_gentle_start`
  - سيروم واحد جديد في المرة — عشان تعرفي إيه اللي ناسبك. `one_serum`
  - بدايات هادية بالليل — الليل أهدى لو في إحساس دفء خفيف. `evening_start`
  - ترطيب بسيط ثابت — روتين هادي من غير تعقيد. `hydration_simple`
  - جليسرين أو هيالورونيك — ترطيب يومي واضح. `ha_glycerin_normal`

### serums_treatments × sensitive (ar)

- **why:** البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free`
  - سيراميدات أو بانثينول — إحساس بهدوء ونعومة. `ceramides`
  - اختبار بقعة صغيرة أولًا — جرّبي على مساحة صغيرة قبل الاستخدام الكامل. `patch_test`
  - سيروم بتركيز هادي في البداية — البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد. `serum_gentle_start`
  - سيروم واحد جديد في المرة — عشان تعرفي إيه اللي ناسبك. `one_serum`

### serums_treatments × unknown (ar)

- **why:** البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free`
  - سيروم بتركيز هادي في البداية — البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد. `serum_gentle_start`
  - سيروم واحد جديد في المرة — عشان تعرفي إيه اللي ناسبك. `one_serum`
  - بدايات هادية بالليل — الليل أهدى لو في إحساس دفء خفيف. `evening_start`
  - ترطيب مناسب لنوع بشرتك — اختاري قوام مريح ليكي. `hydration_suited`

### exfoliators × oily (ar)

- **why:** التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - تقشير لطيف مش يومي بالضرورة — التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة. `exfoliate_spaced`
  - تقشير مرتين في الأسبوع كبداية — زوّدي بس لو بشرتك مرتاحة. `exfoliate_twice`
  - صيغ لطيفة مش مقشّرة بقوة كل ليلة — التقشير اليومي القوي ممكن يضايق. `mild_exfoliant`
  - مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الاستخدام. `general_floor_0`

### exfoliators × dry (ar)

- **why:** التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - تقشير لطيف مش يومي بالضرورة — التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة. `exfoliate_spaced`
  - تقشير مرتين في الأسبوع كبداية — زوّدي بس لو بشرتك مرتاحة. `exfoliate_twice`
  - صيغ لطيفة مش مقشّرة بقوة كل ليلة — التقشير اليومي القوي ممكن يضايق. `mild_exfoliant`
  - مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الاستخدام. `general_floor_0`

### exfoliators × combination (ar)

- **why:** التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free`
  - تقشير لطيف مش يومي بالضرورة — التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة. `exfoliate_spaced`
  - تقشير مرتين في الأسبوع كبداية — زوّدي بس لو بشرتك مرتاحة. `exfoliate_twice`
  - صيغ لطيفة مش مقشّرة بقوة كل ليلة — التقشير اليومي القوي ممكن يضايق. `mild_exfoliant`

### exfoliators × normal (ar)

- **why:** التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - تقشير لطيف مش يومي بالضرورة — التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة. `exfoliate_spaced`
  - تقشير مرتين في الأسبوع كبداية — زوّدي بس لو بشرتك مرتاحة. `exfoliate_twice`
  - صيغ لطيفة مش مقشّرة بقوة كل ليلة — التقشير اليومي القوي ممكن يضايق. `mild_exfoliant`
  - قائمة مكوّنات قصيرة نسبيًا — أسهل تتابعي اللي بيناسبك. `short_list`

### exfoliators × sensitive (ar)

- **why:** التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free`
  - صيغة لطيفة مع اختبار بقعة أولًا — التقشير الهادئ أنسب لو البشرة متضايقة بسهولة. `exfoliant_mild_sensitive`
  - اختبار بقعة صغيرة أولًا — جرّبي على مساحة صغيرة قبل الاستخدام الكامل. `patch_test`
  - تقشير لطيف مش يومي بالضرورة — التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة. `exfoliate_spaced`
  - تقشير مرتين في الأسبوع كبداية — زوّدي بس لو بشرتك مرتاحة. `exfoliate_twice`

### exfoliators × unknown (ar)

- **why:** التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free`
  - تقشير لطيف مش يومي بالضرورة — التقشير المتباعد بيساعد على نعومة الملمس من غير إجهاد البشرة. `exfoliate_spaced`
  - تقشير مرتين في الأسبوع كبداية — زوّدي بس لو بشرتك مرتاحة. `exfoliate_twice`
  - صيغ لطيفة مش مقشّرة بقوة كل ليلة — التقشير اليومي القوي ممكن يضايق. `mild_exfoliant`
  - قائمة مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الشراء. `clear_on_pack`

### moisturizers_barrier × oily (ar)

- **why:** بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - مرطب فيه سيراميدات أو بانثينول — بيدعم إحساس نعومة البشرة. `ceramides`
  - مرطب يناسب نوع بشرتك — بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم. `moisturizer_match`
  - طبقة مرطب بعد السيروم — بيحبس الترطيب أحسن. `layer_after_serum`
  - نياسيناميد — بيساعد على مظهر المسام وتنظيم الإحساس باللمعان. `niacinamide_shine`
  - مرطبات خفيفة زي الجليسرين — ترطيب من غير قوام تقيل. `humectant_light`

### moisturizers_barrier × dry (ar)

- **why:** بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - مرطب فيه سيراميدات أو بانثينول — بيدعم إحساس نعومة البشرة. `ceramides`
  - هيالورونيك أسيد / جليسرين — يسحب الرطوبة للطبقة السطحية. `ha_glycerin`
  - قوام كريمي أو بلسم — بيحبس الترطيب أحسن للبشرة الجافة. `texture_cream_balm`
  - مرطب يناسب نوع بشرتك — بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم. `moisturizer_match`
  - طبقة مرطب بعد السيروم — بيحبس الترطيب أحسن. `layer_after_serum`

### moisturizers_barrier × combination (ar)

- **why:** بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free`
  - مرطب فيه سيراميدات أو بانثينول — بيدعم إحساس نعومة البشرة. `ceramides`
  - مرطب متوازن القوام — لا تقيل أوي ولا خفيف زيادة. `moisturizer_balanced`
  - مرطب يناسب نوع بشرتك — بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم. `moisturizer_match`
  - طبقة مرطب بعد السيروم — بيحبس الترطيب أحسن. `layer_after_serum`

### moisturizers_barrier × normal (ar)

- **why:** بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - مرطب فيه سيراميدات أو بانثينول — بيدعم إحساس نعومة البشرة. `ceramides`
  - مرطب يناسب نوع بشرتك — بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم. `moisturizer_match`
  - طبقة مرطب بعد السيروم — بيحبس الترطيب أحسن. `layer_after_serum`
  - ترطيب بسيط ثابت — روتين هادي من غير تعقيد. `hydration_simple`
  - جليسرين أو هيالورونيك — ترطيب يومي واضح. `ha_glycerin_normal`

### moisturizers_barrier × sensitive (ar)

- **why:** بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free`
  - مرطب فيه سيراميدات أو بانثينول — بيدعم إحساس نعومة البشرة. `ceramides`
  - اختبار بقعة صغيرة أولًا — جرّبي على مساحة صغيرة قبل الاستخدام الكامل. `patch_test`
  - مرطب يناسب نوع بشرتك — بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم. `moisturizer_match`
  - طبقة مرطب بعد السيروم — بيحبس الترطيب أحسن. `layer_after_serum`

### moisturizers_barrier × unknown (ar)

- **why:** بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free`
  - مرطب فيه سيراميدات أو بانثينول — بيدعم إحساس نعومة البشرة. `ceramides`
  - مرطب يناسب نوع بشرتك — بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم. `moisturizer_match`
  - طبقة مرطب بعد السيروم — بيحبس الترطيب أحسن. `layer_after_serum`
  - ترطيب مناسب لنوع بشرتك — اختاري قوام مريح ليكي. `hydration_suited`

### sun_care × oily (ar)

- **why:** التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - واقي شمس يومي SPF 30 أو أعلى — التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة. `spf30`
  - واقي شمس واسع الطيف مع حماية UVA — يغطي UVA و UVB حسب المكتوب على العبوة. `broad_spectrum`
  - قوام جل أو فلويد خفيف — أسهل تلبسيه كل يوم من غير إحساس ثقل. `sunscreen_fluid`
  - قوام ترتاحي بيه كل يوم — الاستمرار أهم من القوام التقيل. `texture_daily`
  - إعادة وضع في النهار لو هتكوني برّه — حسب تعليمات العبوة. `reapply_outdoors`

### sun_care × dry (ar)

- **why:** التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - واقي شمس يومي SPF 30 أو أعلى — التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة. `spf30`
  - واقي شمس واسع الطيف مع حماية UVA — يغطي UVA و UVB حسب المكتوب على العبوة. `broad_spectrum`
  - قوام كريمي مريح — أقل عرضة يحسّس بجفاف بعد الاستخدام. `sunscreen_creamy`
  - قوام ترتاحي بيه كل يوم — الاستمرار أهم من القوام التقيل. `texture_daily`
  - إعادة وضع في النهار لو هتكوني برّه — حسب تعليمات العبوة. `reapply_outdoors`

### sun_care × combination (ar)

- **why:** التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - واقي شمس يومي SPF 30 أو أعلى — التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة. `spf30`
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free`
  - واقي شمس واسع الطيف مع حماية UVA — يغطي UVA و UVB حسب المكتوب على العبوة. `broad_spectrum`
  - قوام ترتاحي بيه كل يوم — الاستمرار أهم من القوام التقيل. `texture_daily`
  - إعادة وضع في النهار لو هتكوني برّه — حسب تعليمات العبوة. `reapply_outdoors`

### sun_care × normal (ar)

- **why:** التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - واقي شمس يومي SPF 30 أو أعلى — التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة. `spf30`
  - واقي شمس واسع الطيف مع حماية UVA — يغطي UVA و UVB حسب المكتوب على العبوة. `broad_spectrum`
  - قوام ترتاحي بيه كل يوم — الاستمرار أهم من القوام التقيل. `texture_daily`
  - إعادة وضع في النهار لو هتكوني برّه — حسب تعليمات العبوة. `reapply_outdoors`
  - واقي شمس يومي بقوام ترتاحي بيه — الاستمرار أهم من القوام التقيل. `sunscreen_daily_habit`

### sun_care × sensitive (ar)

- **why:** التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free`
  - واقي شمس يومي SPF 30 أو أعلى — التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة. `spf30`
  - واقي شمس واسع الطيف مع حماية UVA — يغطي UVA و UVB حسب المكتوب على العبوة. `broad_spectrum`
  - صيغة مناسبة للبشرة الحساسة — أقل عرضة تهيّج مع الاستخدام اليومي. `sunscreen_sensitive`
  - اختبار بقعة صغيرة أولًا — جرّبي على مساحة صغيرة قبل الاستخدام الكامل. `patch_test`

### sun_care × unknown (ar)

- **why:** التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - واقي شمس يومي SPF 30 أو أعلى — التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة. `spf30`
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free`
  - واقي شمس واسع الطيف مع حماية UVA — يغطي UVA و UVB حسب المكتوب على العبوة. `broad_spectrum`
  - قوام ترتاحي بيه كل يوم — الاستمرار أهم من القوام التقيل. `texture_daily`
  - إعادة وضع في النهار لو هتكوني برّه — حسب تعليمات العبوة. `reapply_outdoors`

### eye_care × oily (ar)

- **why:** المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - كريم عين لطيف بدون عطور قوية — المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج. `eye_cream_gentle`
  - قوام خفيف حول العين — المنطقة دي أرق من باقي الوجه. `eye_texture_light`
  - من غير عطور قوية — العطور ممكن تهيّج حوالين العين. `fragrance_free`
  - مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الاستخدام. `general_floor_0`

### eye_care × dry (ar)

- **why:** المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - هيالورونيك أسيد / جليسرين — يسحب الرطوبة للطبقة السطحية. `ha_glycerin`
  - قوام كريمي أغنى حول العين — بيرطّب المنطقة الأرق من غير ريحة قوية. `eye_richer`
  - كريم عين لطيف بدون عطور قوية — المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج. `eye_cream_gentle`
  - قوام خفيف حول العين — المنطقة دي أرق من باقي الوجه. `eye_texture_light`
  - من غير عطور قوية — العطور ممكن تهيّج حوالين العين. `fragrance_free`

### eye_care × combination (ar)

- **why:** المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free`
  - كريم عين لطيف بدون عطور قوية — المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج. `eye_cream_gentle`
  - قوام خفيف حول العين — المنطقة دي أرق من باقي الوجه. `eye_texture_light`
  - مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الاستخدام. `general_floor_0`

### eye_care × normal (ar)

- **why:** المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - كريم عين لطيف بدون عطور قوية — المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج. `eye_cream_gentle`
  - قوام خفيف حول العين — المنطقة دي أرق من باقي الوجه. `eye_texture_light`
  - من غير عطور قوية — العطور ممكن تهيّج حوالين العين. `fragrance_free`
  - قائمة مكوّنات قصيرة نسبيًا — أسهل تتابعي اللي بيناسبك. `short_list`

### eye_care × sensitive (ar)

- **why:** المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free`
  - اختبار بقعة صغيرة أولًا — جرّبي على مساحة صغيرة قبل الاستخدام الكامل. `patch_test`
  - كريم عين لطيف بدون عطور قوية — المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج. `eye_cream_gentle`
  - قوام خفيف حول العين — المنطقة دي أرق من باقي الوجه. `eye_texture_light`

### eye_care × unknown (ar)

- **why:** المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free`
  - كريم عين لطيف بدون عطور قوية — المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج. `eye_cream_gentle`
  - قوام خفيف حول العين — المنطقة دي أرق من باقي الوجه. `eye_texture_light`
  - قائمة مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الشراء. `clear_on_pack`

### masks_extras × oily (ar)

- **why:** بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - ماسك مرطّب أو مهدّئ من وقت للتاني — بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله. `mask_occasional`
  - ماسك مرطّب مرة أو مرتين في الأسبوع — مش كل ليلة. `mask_weekly`
  - اشطفي كويس بعد الماسك — عشان مفيش بقايا تهيّج. `rinse_mask`
  - ماسك طيني لطيف من وقت للتاني — للتوازن من غير ما ينشّف زيادة. `mask_light_clay`

### masks_extras × dry (ar)

- **why:** بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - ماسك مرطّب أو مهدّئ من وقت للتاني — بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله. `mask_occasional`
  - ماسك مرطّب مرة أو مرتين في الأسبوع — مش كل ليلة. `mask_weekly`
  - اشطفي كويس بعد الماسك — عشان مفيش بقايا تهيّج. `rinse_mask`
  - مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الاستخدام. `general_floor_0`

### masks_extras × combination (ar)

- **why:** بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free`
  - ماسك مرطّب أو مهدّئ من وقت للتاني — بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله. `mask_occasional`
  - ماسك مرطّب مرة أو مرتين في الأسبوع — مش كل ليلة. `mask_weekly`
  - اشطفي كويس بعد الماسك — عشان مفيش بقايا تهيّج. `rinse_mask`

### masks_extras × normal (ar)

- **why:** بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - ماسك مرطّب أو مهدّئ من وقت للتاني — بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله. `mask_occasional`
  - ماسك مرطّب مرة أو مرتين في الأسبوع — مش كل ليلة. `mask_weekly`
  - اشطفي كويس بعد الماسك — عشان مفيش بقايا تهيّج. `rinse_mask`
  - قائمة مكوّنات قصيرة نسبيًا — أسهل تتابعي اللي بيناسبك. `short_list`

### masks_extras × sensitive (ar)

- **why:** بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free`
  - اختبار بقعة صغيرة أولًا — جرّبي على مساحة صغيرة قبل الاستخدام الكامل. `patch_test`
  - ماسك مرطّب أو مهدّئ من وقت للتاني — بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله. `mask_occasional`
  - ماسك مرطّب مرة أو مرتين في الأسبوع — مش كل ليلة. `mask_weekly`
  - اشطفي كويس بعد الماسك — عشان مفيش بقايا تهيّج. `rinse_mask`

### masks_extras × unknown (ar)

- **why:** بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free`
  - ماسك مرطّب أو مهدّئ من وقت للتاني — بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله. `mask_occasional`
  - ماسك مرطّب مرة أو مرتين في الأسبوع — مش كل ليلة. `mask_weekly`
  - اشطفي كويس بعد الماسك — عشان مفيش بقايا تهيّج. `rinse_mask`
  - قائمة مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الشراء. `clear_on_pack`

