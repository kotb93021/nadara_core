# Guidance matrix (PROMPT 46F)

Generated from `guidance_for_category` — review wording before shipping.
Run `python scripts/regen_guidance_matrix.py` after changing guidance data.
Default gate `GUIDANCE_EXPERT_GATED_ENABLED=false` (expert_gated bullets omitted).

## Language: en

### cleansers_removers × oily (en)

- **why:** Lifts dirt and oil without leaving skin feeling tight.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - gel or foaming texture that rinses clean but is not harsh — Clears shine without leaving a tight feel. `cleanser_gel_foam` [standard]
  - gentle cleanser — Lifts dirt and oil without leaving skin feeling tight. `gentle_cleanser` [standard]
  - creamy or gentle gel cleanser — Cleanses while keeping skin comfortable. `cleanser_texture` [standard]
  - without harsh sulfates if skin feels dry — Strong cleansers can leave skin feeling stripped. `no_harsh_sulfates` [standard]

### cleansers_removers × dry (en)

- **why:** Lifts dirt and oil without leaving skin feeling tight.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - creamy cleanser that does not strip — Cleanses while easing that tight feel. `cleanser_creamy` [standard]
  - gentle cleanser — Lifts dirt and oil without leaving skin feeling tight. `gentle_cleanser` [standard]
  - creamy or gentle gel cleanser — Cleanses while keeping skin comfortable. `cleanser_texture` [standard]
  - without harsh sulfates if skin feels dry — Strong cleansers can leave skin feeling stripped. `no_harsh_sulfates` [standard]

### cleansers_removers × combination (en)

- **why:** Lifts dirt and oil without leaving skin feeling tight.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free` [standard]
  - gentle cleanser — Lifts dirt and oil without leaving skin feeling tight. `gentle_cleanser` [standard]
  - creamy or gentle gel cleanser — Cleanses while keeping skin comfortable. `cleanser_texture` [standard]
  - without harsh sulfates if skin feels dry — Strong cleansers can leave skin feeling stripped. `no_harsh_sulfates` [standard]

### cleansers_removers × normal (en)

- **why:** Lifts dirt and oil without leaving skin feeling tight.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - gentle cleanser — Lifts dirt and oil without leaving skin feeling tight. `gentle_cleanser` [standard]
  - creamy or gentle gel cleanser — Cleanses while keeping skin comfortable. `cleanser_texture` [standard]
  - without harsh sulfates if skin feels dry — Strong cleansers can leave skin feeling stripped. `no_harsh_sulfates` [standard]
  - relatively short ingredient lists — Easier to track what suits you. `short_list` [standard]

### cleansers_removers × sensitive (en)

- **why:** Lifts dirt and oil without leaving skin feeling tight.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free` [standard]
  - simple mild cleanser — Cleanses calmly without extra irritants. `cleanser_simple_sensitive` [standard]
  - gentle cleanser — Lifts dirt and oil without leaving skin feeling tight. `gentle_cleanser` [standard]
  - creamy or gentle gel cleanser — Cleanses while keeping skin comfortable. `cleanser_texture` [standard]
  - without harsh sulfates if skin feels dry — Strong cleansers can leave skin feeling stripped. `no_harsh_sulfates` [standard]

### cleansers_removers × unknown (en)

- **why:** Lifts dirt and oil without leaving skin feeling tight.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free` [standard]
  - gentle cleanser — Lifts dirt and oil without leaving skin feeling tight. `gentle_cleanser` [standard]
  - creamy or gentle gel cleanser — Cleanses while keeping skin comfortable. `cleanser_texture` [standard]
  - without harsh sulfates if skin feels dry — Strong cleansers can leave skin feeling stripped. `no_harsh_sulfates` [standard]
  - a clear on-pack ingredient list — So you can scan it before buying. `clear_on_pack` [standard]

### toners_mists × oily (en)

- **why:** Adds a light hydration step after cleansing without harsh alcohol.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - simple hydrating toner — Adds a light hydration step after cleansing without harsh alcohol. `toner_hydrating` [standard]
  - toner with humectants like glycerin — Hydrates without a sticky finish. `toner_humectant` [standard]
  - calming mist as needed — Not a substitute for moisturizer. `calming_mist` [standard]
  - niacinamide — Helps with the look of pores and shine feel. `niacinamide_shine` [standard]
  - light humectants like glycerin — Hydration without a heavy feel. `humectant_light` [standard]

### toners_mists × dry (en)

- **why:** Adds a light hydration step after cleansing without harsh alcohol.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - ceramides — Support a comfortable, moisturized skin feel. `ceramides` [standard]
  - hyaluronic acid / glycerin — Draws moisture to the surface layers. `ha_glycerin` [standard]
  - simple hydrating toner — Adds a light hydration step after cleansing without harsh alcohol. `toner_hydrating` [standard]
  - toner with humectants like glycerin — Hydrates without a sticky finish. `toner_humectant` [standard]
  - calming mist as needed — Not a substitute for moisturizer. `calming_mist` [standard]

### toners_mists × combination (en)

- **why:** Adds a light hydration step after cleansing without harsh alcohol.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free` [standard]
  - simple hydrating toner — Adds a light hydration step after cleansing without harsh alcohol. `toner_hydrating` [standard]
  - toner with humectants like glycerin — Hydrates without a sticky finish. `toner_humectant` [standard]
  - calming mist as needed — Not a substitute for moisturizer. `calming_mist` [standard]
  - glycerin / panthenol — Gentle all-day hydration feel. `glycerin_panthenol` [standard]

### toners_mists × normal (en)

- **why:** Adds a light hydration step after cleansing without harsh alcohol.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - simple hydrating toner — Adds a light hydration step after cleansing without harsh alcohol. `toner_hydrating` [standard]
  - toner with humectants like glycerin — Hydrates without a sticky finish. `toner_humectant` [standard]
  - calming mist as needed — Not a substitute for moisturizer. `calming_mist` [standard]
  - simple steady hydration — A calm routine without extra complexity. `hydration_simple` [standard]
  - glycerin or hyaluronic acid — Straightforward daily hydration. `ha_glycerin_normal` [standard]

### toners_mists × sensitive (en)

- **why:** Adds a light hydration step after cleansing without harsh alcohol.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free` [standard]
  - ceramides or panthenol — A calmer, softer skin feel. `ceramides` [standard]
  - simple hydrating toner — Adds a light hydration step after cleansing without harsh alcohol. `toner_hydrating` [standard]
  - toner with humectants like glycerin — Hydrates without a sticky finish. `toner_humectant` [standard]
  - calming mist as needed — Not a substitute for moisturizer. `calming_mist` [standard]

### toners_mists × unknown (en)

- **why:** Adds a light hydration step after cleansing without harsh alcohol.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free` [standard]
  - simple hydrating toner — Adds a light hydration step after cleansing without harsh alcohol. `toner_hydrating` [standard]
  - toner with humectants like glycerin — Hydrates without a sticky finish. `toner_humectant` [standard]
  - calming mist as needed — Not a substitute for moisturizer. `calming_mist` [standard]
  - hydration suited to your skin — Pick a texture that feels comfortable on you. `hydration_suited` [standard]

### serums_treatments × oily (en)

- **why:** A gentle start lowers the chance of irritation with a new active.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - serum actives started gently — A gentle start lowers the chance of irritation with a new active. `serum_gentle_start` [standard]
  - one new serum at a time — So you can tell what suits you. `one_serum` [standard]
  - niacinamide — Helps with the look of pores and shine feel. `niacinamide_shine` [standard]
  - light humectants like glycerin — Hydration without a heavy feel. `humectant_light` [standard]
  - gel / light lotion textures — Less likely to feel greasy on oily skin. `texture_gel_lotion` [standard]

### serums_treatments × dry (en)

- **why:** A gentle start lowers the chance of irritation with a new active.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - ceramides — Support a comfortable, moisturized skin feel. `ceramides` [standard]
  - hyaluronic acid / glycerin — Draws moisture to the surface layers. `ha_glycerin` [standard]
  - serum actives started gently — A gentle start lowers the chance of irritation with a new active. `serum_gentle_start` [standard]
  - one new serum at a time — So you can tell what suits you. `one_serum` [standard]

### serums_treatments × combination (en)

- **why:** A gentle start lowers the chance of irritation with a new active.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free` [standard]
  - serum actives started gently — A gentle start lowers the chance of irritation with a new active. `serum_gentle_start` [standard]
  - one new serum at a time — So you can tell what suits you. `one_serum` [standard]
  - niacinamide — Often suits mixed oily and dry areas. `niacinamide_mixed` [standard]
  - glycerin / panthenol — Gentle all-day hydration feel. `glycerin_panthenol` [standard]

### serums_treatments × normal (en)

- **why:** A gentle start lowers the chance of irritation with a new active.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - serum actives started gently — A gentle start lowers the chance of irritation with a new active. `serum_gentle_start` [standard]
  - one new serum at a time — So you can tell what suits you. `one_serum` [standard]
  - simple steady hydration — A calm routine without extra complexity. `hydration_simple` [standard]
  - glycerin or hyaluronic acid — Straightforward daily hydration. `ha_glycerin_normal` [standard]
  - relatively short ingredient lists — Easier to track what suits you. `short_list` [standard]

### serums_treatments × sensitive (en)

- **why:** A gentle start lowers the chance of irritation with a new active.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free` [standard]
  - ceramides or panthenol — A calmer, softer skin feel. `ceramides` [standard]
  - patch-test first — Try a small area before full use. `patch_test` [standard]
  - serum actives started gently — A gentle start lowers the chance of irritation with a new active. `serum_gentle_start` [standard]
  - one new serum at a time — So you can tell what suits you. `one_serum` [standard]

### serums_treatments × unknown (en)

- **why:** A gentle start lowers the chance of irritation with a new active.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free` [standard]
  - serum actives started gently — A gentle start lowers the chance of irritation with a new active. `serum_gentle_start` [standard]
  - one new serum at a time — So you can tell what suits you. `one_serum` [standard]
  - hydration suited to your skin — Pick a texture that feels comfortable on you. `hydration_suited` [standard]
  - a clear on-pack ingredient list — So you can scan it before buying. `clear_on_pack` [standard]

### exfoliators × oily (en)

- **why:** Mild formulas are less likely to bother skin than strong peels.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - mild exfoliating formula — Mild formulas are less likely to bother skin than strong peels. `mild_exfoliant` [standard]
  - a texture that feels comfortable — Without a heavy or tight feel. `floor_texture` [standard]
  - fragrance-free when possible — Fragrance can bother some skins. `floor_fragrance` [standard]

### exfoliators × dry (en)

- **why:** Mild formulas are less likely to bother skin than strong peels.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - mild exfoliating formula — Mild formulas are less likely to bother skin than strong peels. `mild_exfoliant` [standard]
  - a texture that feels comfortable — Without a heavy or tight feel. `floor_texture` [standard]
  - fragrance-free when possible — Fragrance can bother some skins. `floor_fragrance` [standard]

### exfoliators × combination (en)

- **why:** Mild formulas are less likely to bother skin than strong peels.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free` [standard]
  - mild exfoliating formula — Mild formulas are less likely to bother skin than strong peels. `mild_exfoliant` [standard]
  - a texture that feels comfortable — Without a heavy or tight feel. `floor_texture` [standard]

### exfoliators × normal (en)

- **why:** Mild formulas are less likely to bother skin than strong peels.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - mild exfoliating formula — Mild formulas are less likely to bother skin than strong peels. `mild_exfoliant` [standard]
  - relatively short ingredient lists — Easier to track what suits you. `short_list` [standard]
  - a texture that feels comfortable — Without a heavy or tight feel. `floor_texture` [standard]

### exfoliators × sensitive (en)

- **why:** Mild formulas are less likely to bother skin than strong peels.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free` [standard]
  - mild formula, patch-test first — A mild pace suits skin that reacts easily. `exfoliant_mild_sensitive` [standard]
  - patch-test first — Try a small area before full use. `patch_test` [standard]
  - mild exfoliating formula — Mild formulas are less likely to bother skin than strong peels. `mild_exfoliant` [standard]

### exfoliators × unknown (en)

- **why:** Mild formulas are less likely to bother skin than strong peels.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free` [standard]
  - mild exfoliating formula — Mild formulas are less likely to bother skin than strong peels. `mild_exfoliant` [standard]
  - a clear on-pack ingredient list — So you can scan it before buying. `clear_on_pack` [standard]

### moisturizers_barrier × oily (en)

- **why:** Hydrates the surface and eases tightness through the day.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - moisturizer with ceramides or panthenol — Supports a soft, comfortable skin feel. `ceramides` [standard]
  - moisturizer matched to your skin — Hydrates the surface and eases tightness through the day. `moisturizer_match` [standard]
  - moisturizer layered after serum — Helps lock in hydration. `layer_after_serum` [standard]
  - niacinamide — Helps with the look of pores and shine feel. `niacinamide_shine` [standard]
  - light humectants like glycerin — Hydration without a heavy feel. `humectant_light` [standard]

### moisturizers_barrier × dry (en)

- **why:** Hydrates the surface and eases tightness through the day.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - moisturizer with ceramides or panthenol — Supports a soft, comfortable skin feel. `ceramides` [standard]
  - hyaluronic acid / glycerin — Draws moisture to the surface layers. `ha_glycerin` [standard]
  - cream or balm textures — Helps hold moisture on dry skin. `texture_cream_balm` [standard]
  - moisturizer matched to your skin — Hydrates the surface and eases tightness through the day. `moisturizer_match` [standard]
  - moisturizer layered after serum — Helps lock in hydration. `layer_after_serum` [standard]

### moisturizers_barrier × combination (en)

- **why:** Hydrates the surface and eases tightness through the day.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free` [standard]
  - moisturizer with ceramides or panthenol — Supports a soft, comfortable skin feel. `ceramides` [standard]
  - balanced-texture moisturizer — Neither too heavy nor too thin. `moisturizer_balanced` [standard]
  - moisturizer matched to your skin — Hydrates the surface and eases tightness through the day. `moisturizer_match` [standard]
  - moisturizer layered after serum — Helps lock in hydration. `layer_after_serum` [standard]

### moisturizers_barrier × normal (en)

- **why:** Hydrates the surface and eases tightness through the day.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - moisturizer with ceramides or panthenol — Supports a soft, comfortable skin feel. `ceramides` [standard]
  - moisturizer matched to your skin — Hydrates the surface and eases tightness through the day. `moisturizer_match` [standard]
  - moisturizer layered after serum — Helps lock in hydration. `layer_after_serum` [standard]
  - simple steady hydration — A calm routine without extra complexity. `hydration_simple` [standard]
  - glycerin or hyaluronic acid — Straightforward daily hydration. `ha_glycerin_normal` [standard]

### moisturizers_barrier × sensitive (en)

- **why:** Hydrates the surface and eases tightness through the day.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free` [standard]
  - moisturizer with ceramides or panthenol — Supports a soft, comfortable skin feel. `ceramides` [standard]
  - patch-test first — Try a small area before full use. `patch_test` [standard]
  - moisturizer matched to your skin — Hydrates the surface and eases tightness through the day. `moisturizer_match` [standard]
  - moisturizer layered after serum — Helps lock in hydration. `layer_after_serum` [standard]

### moisturizers_barrier × unknown (en)

- **why:** Hydrates the surface and eases tightness through the day.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free` [standard]
  - moisturizer with ceramides or panthenol — Supports a soft, comfortable skin feel. `ceramides` [standard]
  - moisturizer matched to your skin — Hydrates the surface and eases tightness through the day. `moisturizer_match` [standard]
  - moisturizer layered after serum — Helps lock in hydration. `layer_after_serum` [standard]
  - hydration suited to your skin — Pick a texture that feels comfortable on you. `hydration_suited` [standard]

### sun_care × oily (en)

- **why:** UV exposure is a main driver of dark spots and skin dullness.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - daily sunscreen SPF 30 or higher — UV exposure is a main driver of dark spots and skin dullness. `spf30` [standard]
  - broad-spectrum sunscreen with UVA protection — Covers UVA and UVB as labeled on pack. `broad_spectrum` [standard]
  - light gel or fluid texture — Easier to wear daily without a heavy feel. `sunscreen_fluid` [standard]
  - a texture you will actually wear daily — Consistency matters more than a heavy feel. `texture_daily` [standard]
  - reapply outdoors during the day — Follow the on-pack directions. `reapply_outdoors` [standard]

### sun_care × dry (en)

- **why:** UV exposure is a main driver of dark spots and skin dullness.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - daily sunscreen SPF 30 or higher — UV exposure is a main driver of dark spots and skin dullness. `spf30` [standard]
  - broad-spectrum sunscreen with UVA protection — Covers UVA and UVB as labeled on pack. `broad_spectrum` [standard]
  - creamy, comfortable texture — Less likely to feel drying after use. `sunscreen_creamy` [standard]
  - a texture you will actually wear daily — Consistency matters more than a heavy feel. `texture_daily` [standard]
  - reapply outdoors during the day — Follow the on-pack directions. `reapply_outdoors` [standard]

### sun_care × combination (en)

- **why:** UV exposure is a main driver of dark spots and skin dullness.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - daily sunscreen SPF 30 or higher — UV exposure is a main driver of dark spots and skin dullness. `spf30` [standard]
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free` [standard]
  - broad-spectrum sunscreen with UVA protection — Covers UVA and UVB as labeled on pack. `broad_spectrum` [standard]
  - a texture you will actually wear daily — Consistency matters more than a heavy feel. `texture_daily` [standard]
  - reapply outdoors during the day — Follow the on-pack directions. `reapply_outdoors` [standard]

### sun_care × normal (en)

- **why:** UV exposure is a main driver of dark spots and skin dullness.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - daily sunscreen SPF 30 or higher — UV exposure is a main driver of dark spots and skin dullness. `spf30` [standard]
  - broad-spectrum sunscreen with UVA protection — Covers UVA and UVB as labeled on pack. `broad_spectrum` [standard]
  - a texture you will actually wear daily — Consistency matters more than a heavy feel. `texture_daily` [standard]
  - reapply outdoors during the day — Follow the on-pack directions. `reapply_outdoors` [standard]
  - daily sunscreen in a texture you will wear — Consistency matters more than a heavy feel. `sunscreen_daily_habit` [standard]

### sun_care × sensitive (en)

- **why:** UV exposure is a main driver of dark spots and skin dullness.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free` [standard]
  - daily sunscreen SPF 30 or higher — UV exposure is a main driver of dark spots and skin dullness. `spf30` [standard]
  - broad-spectrum sunscreen with UVA protection — Covers UVA and UVB as labeled on pack. `broad_spectrum` [standard]
  - formula made for sensitive skin — Less likely to bother skin with daily wear. `sunscreen_sensitive` [standard]
  - patch-test first — Try a small area before full use. `patch_test` [standard]

### sun_care × unknown (en)

- **why:** UV exposure is a main driver of dark spots and skin dullness.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - daily sunscreen SPF 30 or higher — UV exposure is a main driver of dark spots and skin dullness. `spf30` [standard]
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free` [standard]
  - broad-spectrum sunscreen with UVA protection — Covers UVA and UVB as labeled on pack. `broad_spectrum` [standard]
  - a texture you will actually wear daily — Consistency matters more than a heavy feel. `texture_daily` [standard]
  - reapply outdoors during the day — Follow the on-pack directions. `reapply_outdoors` [standard]

### eye_care × oily (en)

- **why:** This thinner area stays calmer with gentle, low-scent formulas.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - gentle eye cream without strong fragrance — This thinner area stays calmer with gentle, low-scent formulas. `eye_cream_gentle` [standard]
  - light texture around the eyes — This area is thinner than the rest of the face. `eye_texture_light` [standard]
  - without strong fragrance — Fragrance can bother the eye area. `fragrance_free` [standard]

### eye_care × dry (en)

- **why:** This thinner area stays calmer with gentle, low-scent formulas.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - hyaluronic acid / glycerin — Draws moisture to the surface layers. `ha_glycerin` [standard]
  - richer cream texture around the eyes — Hydrates the thinner area without a strong scent. `eye_richer` [standard]
  - gentle eye cream without strong fragrance — This thinner area stays calmer with gentle, low-scent formulas. `eye_cream_gentle` [standard]
  - light texture around the eyes — This area is thinner than the rest of the face. `eye_texture_light` [standard]
  - without strong fragrance — Fragrance can bother the eye area. `fragrance_free` [standard]

### eye_care × combination (en)

- **why:** This thinner area stays calmer with gentle, low-scent formulas.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free` [standard]
  - gentle eye cream without strong fragrance — This thinner area stays calmer with gentle, low-scent formulas. `eye_cream_gentle` [standard]
  - light texture around the eyes — This area is thinner than the rest of the face. `eye_texture_light` [standard]

### eye_care × normal (en)

- **why:** This thinner area stays calmer with gentle, low-scent formulas.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - gentle eye cream without strong fragrance — This thinner area stays calmer with gentle, low-scent formulas. `eye_cream_gentle` [standard]
  - light texture around the eyes — This area is thinner than the rest of the face. `eye_texture_light` [standard]
  - without strong fragrance — Fragrance can bother the eye area. `fragrance_free` [standard]
  - relatively short ingredient lists — Easier to track what suits you. `short_list` [standard]

### eye_care × sensitive (en)

- **why:** This thinner area stays calmer with gentle, low-scent formulas.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free` [standard]
  - patch-test first — Try a small area before full use. `patch_test` [standard]
  - gentle eye cream without strong fragrance — This thinner area stays calmer with gentle, low-scent formulas. `eye_cream_gentle` [standard]
  - light texture around the eyes — This area is thinner than the rest of the face. `eye_texture_light` [standard]

### eye_care × unknown (en)

- **why:** This thinner area stays calmer with gentle, low-scent formulas.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free` [standard]
  - gentle eye cream without strong fragrance — This thinner area stays calmer with gentle, low-scent formulas. `eye_cream_gentle` [standard]
  - light texture around the eyes — This area is thinner than the rest of the face. `eye_texture_light` [standard]
  - a clear on-pack ingredient list — So you can scan it before buying. `clear_on_pack` [standard]

### masks_extras × oily (en)

- **why:** Supports daily care on rest days without replacing it.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - occasional hydrating or calming mask — Supports daily care on rest days without replacing it. `mask_occasional` [standard]
  - rinse well after the mask — So leftover product does not linger. `rinse_mask` [standard]
  - occasional gentle clay-style mask — For balance without over-drying. `mask_light_clay` [standard]

### masks_extras × dry (en)

- **why:** Supports daily care on rest days without replacing it.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - occasional hydrating or calming mask — Supports daily care on rest days without replacing it. `mask_occasional` [standard]
  - rinse well after the mask — So leftover product does not linger. `rinse_mask` [standard]
  - a texture that feels comfortable — Without a heavy or tight feel. `floor_texture` [standard]

### masks_extras × combination (en)

- **why:** Supports daily care on rest days without replacing it.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fewer scent-related irritants on reactive zones. `fragrance_free` [standard]
  - occasional hydrating or calming mask — Supports daily care on rest days without replacing it. `mask_occasional` [standard]
  - rinse well after the mask — So leftover product does not linger. `rinse_mask` [standard]

### masks_extras × normal (en)

- **why:** Supports daily care on rest days without replacing it.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - occasional hydrating or calming mask — Supports daily care on rest days without replacing it. `mask_occasional` [standard]
  - rinse well after the mask — So leftover product does not linger. `rinse_mask` [standard]
  - relatively short ingredient lists — Easier to track what suits you. `short_list` [standard]

### masks_extras × sensitive (en)

- **why:** Supports daily care on rest days without replacing it.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free / no parfum — Fragrance is a common sensitizer. `fragrance_free` [standard]
  - patch-test first — Try a small area before full use. `patch_test` [standard]
  - occasional hydrating or calming mask — Supports daily care on rest days without replacing it. `mask_occasional` [standard]
  - rinse well after the mask — So leftover product does not linger. `rinse_mask` [standard]

### masks_extras × unknown (en)

- **why:** Supports daily care on rest days without replacing it.
- **scan_next:** When you find a product that fits, scan it in the app before adding it to your routine.
- **look_for:**
  - fragrance-free when possible — Fragrance can bother some skins. `fragrance_free` [standard]
  - occasional hydrating or calming mask — Supports daily care on rest days without replacing it. `mask_occasional` [standard]
  - rinse well after the mask — So leftover product does not linger. `rinse_mask` [standard]
  - a clear on-pack ingredient list — So you can scan it before buying. `clear_on_pack` [standard]

## Language: ar

### cleansers_removers × oily (ar)

- **why:** بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - قوام جل أو رغوي ينضّف كويس من غير قسوة — ينضّف اللمعان من غير ما يسيّب شد. `cleanser_gel_foam` [standard]
  - غسول لطيف — بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة. `gentle_cleanser` [standard]
  - غسول كريمي أو جل لطيف — ينضّف وبيرطب إحساس البشرة في نفس الوقت. `cleanser_texture` [standard]
  - من غير كبريتات قاسية لو بشرتك ناشفة — المنظفات القوية ممكن تنشّف زيادة. `no_harsh_sulfates` [standard]

### cleansers_removers × dry (ar)

- **why:** بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - غسول كريمي مش منشّف — ينضّف وبيريح الإحساس بالشد. `cleanser_creamy` [standard]
  - غسول لطيف — بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة. `gentle_cleanser` [standard]
  - غسول كريمي أو جل لطيف — ينضّف وبيرطب إحساس البشرة في نفس الوقت. `cleanser_texture` [standard]
  - من غير كبريتات قاسية لو بشرتك ناشفة — المنظفات القوية ممكن تنشّف زيادة. `no_harsh_sulfates` [standard]

### cleansers_removers × combination (ar)

- **why:** بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free` [standard]
  - غسول لطيف — بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة. `gentle_cleanser` [standard]
  - غسول كريمي أو جل لطيف — ينضّف وبيرطب إحساس البشرة في نفس الوقت. `cleanser_texture` [standard]
  - من غير كبريتات قاسية لو بشرتك ناشفة — المنظفات القوية ممكن تنشّف زيادة. `no_harsh_sulfates` [standard]

### cleansers_removers × normal (ar)

- **why:** بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - غسول لطيف — بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة. `gentle_cleanser` [standard]
  - غسول كريمي أو جل لطيف — ينضّف وبيرطب إحساس البشرة في نفس الوقت. `cleanser_texture` [standard]
  - من غير كبريتات قاسية لو بشرتك ناشفة — المنظفات القوية ممكن تنشّف زيادة. `no_harsh_sulfates` [standard]
  - قائمة مكوّنات قصيرة نسبيًا — أسهل تتابعي اللي بيناسبك. `short_list` [standard]

### cleansers_removers × sensitive (ar)

- **why:** بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free` [standard]
  - غسول بسيط ولطيف — ينضّف بهدوء من غير مهيجات زيادة. `cleanser_simple_sensitive` [standard]
  - غسول لطيف — بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة. `gentle_cleanser` [standard]
  - غسول كريمي أو جل لطيف — ينضّف وبيرطب إحساس البشرة في نفس الوقت. `cleanser_texture` [standard]
  - من غير كبريتات قاسية لو بشرتك ناشفة — المنظفات القوية ممكن تنشّف زيادة. `no_harsh_sulfates` [standard]

### cleansers_removers × unknown (ar)

- **why:** بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free` [standard]
  - غسول لطيف — بيشيل الأوساخ والزيوت من غير ما يسيّب شد على البشرة. `gentle_cleanser` [standard]
  - غسول كريمي أو جل لطيف — ينضّف وبيرطب إحساس البشرة في نفس الوقت. `cleanser_texture` [standard]
  - من غير كبريتات قاسية لو بشرتك ناشفة — المنظفات القوية ممكن تنشّف زيادة. `no_harsh_sulfates` [standard]
  - قائمة مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الشراء. `clear_on_pack` [standard]

### toners_mists × oily (ar)

- **why:** بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - تونر مرطّب بسيط — بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد. `toner_hydrating` [standard]
  - تونر فيه مرطبات زي الجليسرين — بيرطّب من غير ما يلمّع زيادة. `toner_humectant` [standard]
  - رذاذ مهدّئ للاستخدام حسب الحاجة — مش بديل عن المرطب. `calming_mist` [standard]
  - نياسيناميد — بيساعد على مظهر المسام وتنظيم الإحساس باللمعان. `niacinamide_shine` [standard]
  - مرطبات خفيفة زي الجليسرين — ترطيب من غير قوام تقيل. `humectant_light` [standard]

### toners_mists × dry (ar)

- **why:** بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - سيراميدات — بتدعم إحساس نعومة البشرة بالترطيب. `ceramides` [standard]
  - هيالورونيك أسيد / جليسرين — يسحب الرطوبة للطبقة السطحية. `ha_glycerin` [standard]
  - تونر مرطّب بسيط — بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد. `toner_hydrating` [standard]
  - تونر فيه مرطبات زي الجليسرين — بيرطّب من غير ما يلمّع زيادة. `toner_humectant` [standard]
  - رذاذ مهدّئ للاستخدام حسب الحاجة — مش بديل عن المرطب. `calming_mist` [standard]

### toners_mists × combination (ar)

- **why:** بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free` [standard]
  - تونر مرطّب بسيط — بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد. `toner_hydrating` [standard]
  - تونر فيه مرطبات زي الجليسرين — بيرطّب من غير ما يلمّع زيادة. `toner_humectant` [standard]
  - رذاذ مهدّئ للاستخدام حسب الحاجة — مش بديل عن المرطب. `calming_mist` [standard]
  - جليسرين / بانثينول — ترطيب لطيف على طول اليوم. `glycerin_panthenol` [standard]

### toners_mists × normal (ar)

- **why:** بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - تونر مرطّب بسيط — بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد. `toner_hydrating` [standard]
  - تونر فيه مرطبات زي الجليسرين — بيرطّب من غير ما يلمّع زيادة. `toner_humectant` [standard]
  - رذاذ مهدّئ للاستخدام حسب الحاجة — مش بديل عن المرطب. `calming_mist` [standard]
  - ترطيب بسيط ثابت — روتين هادي من غير تعقيد. `hydration_simple` [standard]
  - جليسرين أو هيالورونيك — ترطيب يومي واضح. `ha_glycerin_normal` [standard]

### toners_mists × sensitive (ar)

- **why:** بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free` [standard]
  - سيراميدات أو بانثينول — إحساس بهدوء ونعومة. `ceramides` [standard]
  - تونر مرطّب بسيط — بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد. `toner_hydrating` [standard]
  - تونر فيه مرطبات زي الجليسرين — بيرطّب من غير ما يلمّع زيادة. `toner_humectant` [standard]
  - رذاذ مهدّئ للاستخدام حسب الحاجة — مش بديل عن المرطب. `calming_mist` [standard]

### toners_mists × unknown (ar)

- **why:** بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free` [standard]
  - تونر مرطّب بسيط — بيرطّب بعد الغسول من غير ما يعتمد على كحول حاد. `toner_hydrating` [standard]
  - تونر فيه مرطبات زي الجليسرين — بيرطّب من غير ما يلمّع زيادة. `toner_humectant` [standard]
  - رذاذ مهدّئ للاستخدام حسب الحاجة — مش بديل عن المرطب. `calming_mist` [standard]
  - ترطيب مناسب لنوع بشرتك — اختاري قوام مريح ليكي. `hydration_suited` [standard]

### serums_treatments × oily (ar)

- **why:** البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - سيروم بتركيز هادي في البداية — البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد. `serum_gentle_start` [standard]
  - سيروم واحد جديد في المرة — عشان تعرفي إيه اللي ناسبك. `one_serum` [standard]
  - نياسيناميد — بيساعد على مظهر المسام وتنظيم الإحساس باللمعان. `niacinamide_shine` [standard]
  - مرطبات خفيفة زي الجليسرين — ترطيب من غير قوام تقيل. `humectant_light` [standard]
  - قوام جل / لوشن خفيف — أقل عرضة يحسّس باللزوجة على البشرة الدهنية. `texture_gel_lotion` [standard]

### serums_treatments × dry (ar)

- **why:** البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - سيراميدات — بتدعم إحساس نعومة البشرة بالترطيب. `ceramides` [standard]
  - هيالورونيك أسيد / جليسرين — يسحب الرطوبة للطبقة السطحية. `ha_glycerin` [standard]
  - سيروم بتركيز هادي في البداية — البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد. `serum_gentle_start` [standard]
  - سيروم واحد جديد في المرة — عشان تعرفي إيه اللي ناسبك. `one_serum` [standard]

### serums_treatments × combination (ar)

- **why:** البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free` [standard]
  - سيروم بتركيز هادي في البداية — البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد. `serum_gentle_start` [standard]
  - سيروم واحد جديد في المرة — عشان تعرفي إيه اللي ناسبك. `one_serum` [standard]
  - نياسيناميد — مناسب لمناطق الدهنية والجافة مع بعض. `niacinamide_mixed` [standard]
  - جليسرين / بانثينول — ترطيب لطيف على طول اليوم. `glycerin_panthenol` [standard]

### serums_treatments × normal (ar)

- **why:** البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - سيروم بتركيز هادي في البداية — البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد. `serum_gentle_start` [standard]
  - سيروم واحد جديد في المرة — عشان تعرفي إيه اللي ناسبك. `one_serum` [standard]
  - ترطيب بسيط ثابت — روتين هادي من غير تعقيد. `hydration_simple` [standard]
  - جليسرين أو هيالورونيك — ترطيب يومي واضح. `ha_glycerin_normal` [standard]
  - قائمة مكوّنات قصيرة نسبيًا — أسهل تتابعي اللي بيناسبك. `short_list` [standard]

### serums_treatments × sensitive (ar)

- **why:** البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free` [standard]
  - سيراميدات أو بانثينول — إحساس بهدوء ونعومة. `ceramides` [standard]
  - اختبار بقعة صغيرة أولًا — جرّبي على مساحة صغيرة قبل الاستخدام الكامل. `patch_test` [standard]
  - سيروم بتركيز هادي في البداية — البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد. `serum_gentle_start` [standard]
  - سيروم واحد جديد في المرة — عشان تعرفي إيه اللي ناسبك. `one_serum` [standard]

### serums_treatments × unknown (ar)

- **why:** البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free` [standard]
  - سيروم بتركيز هادي في البداية — البداية الهادية بتقلل فرصة التهيّج لما تجرّبي نشط جديد. `serum_gentle_start` [standard]
  - سيروم واحد جديد في المرة — عشان تعرفي إيه اللي ناسبك. `one_serum` [standard]
  - ترطيب مناسب لنوع بشرتك — اختاري قوام مريح ليكي. `hydration_suited` [standard]
  - قائمة مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الشراء. `clear_on_pack` [standard]

### exfoliators × oily (ar)

- **why:** الصيغ الهادية أقل عرضة تهيّج من التقشير القوي.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - صيغة تقشير لطيفة — الصيغ الهادية أقل عرضة تهيّج من التقشير القوي. `mild_exfoliant` [standard]
  - قوام مريح على بشرتك — من غير إحساس ثقل أو شد زيادة. `floor_texture` [standard]
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `floor_fragrance` [standard]

### exfoliators × dry (ar)

- **why:** الصيغ الهادية أقل عرضة تهيّج من التقشير القوي.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - صيغة تقشير لطيفة — الصيغ الهادية أقل عرضة تهيّج من التقشير القوي. `mild_exfoliant` [standard]
  - قوام مريح على بشرتك — من غير إحساس ثقل أو شد زيادة. `floor_texture` [standard]
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `floor_fragrance` [standard]

### exfoliators × combination (ar)

- **why:** الصيغ الهادية أقل عرضة تهيّج من التقشير القوي.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free` [standard]
  - صيغة تقشير لطيفة — الصيغ الهادية أقل عرضة تهيّج من التقشير القوي. `mild_exfoliant` [standard]
  - قوام مريح على بشرتك — من غير إحساس ثقل أو شد زيادة. `floor_texture` [standard]

### exfoliators × normal (ar)

- **why:** الصيغ الهادية أقل عرضة تهيّج من التقشير القوي.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - صيغة تقشير لطيفة — الصيغ الهادية أقل عرضة تهيّج من التقشير القوي. `mild_exfoliant` [standard]
  - قائمة مكوّنات قصيرة نسبيًا — أسهل تتابعي اللي بيناسبك. `short_list` [standard]
  - قوام مريح على بشرتك — من غير إحساس ثقل أو شد زيادة. `floor_texture` [standard]

### exfoliators × sensitive (ar)

- **why:** الصيغ الهادية أقل عرضة تهيّج من التقشير القوي.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free` [standard]
  - صيغة لطيفة مع اختبار بقعة أولًا — التقشير الهادئ أنسب لو البشرة متضايقة بسهولة. `exfoliant_mild_sensitive` [standard]
  - اختبار بقعة صغيرة أولًا — جرّبي على مساحة صغيرة قبل الاستخدام الكامل. `patch_test` [standard]
  - صيغة تقشير لطيفة — الصيغ الهادية أقل عرضة تهيّج من التقشير القوي. `mild_exfoliant` [standard]

### exfoliators × unknown (ar)

- **why:** الصيغ الهادية أقل عرضة تهيّج من التقشير القوي.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free` [standard]
  - صيغة تقشير لطيفة — الصيغ الهادية أقل عرضة تهيّج من التقشير القوي. `mild_exfoliant` [standard]
  - قائمة مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الشراء. `clear_on_pack` [standard]

### moisturizers_barrier × oily (ar)

- **why:** بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - مرطب فيه سيراميدات أو بانثينول — بيدعم إحساس نعومة البشرة. `ceramides` [standard]
  - مرطب يناسب نوع بشرتك — بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم. `moisturizer_match` [standard]
  - طبقة مرطب بعد السيروم — بيحبس الترطيب أحسن. `layer_after_serum` [standard]
  - نياسيناميد — بيساعد على مظهر المسام وتنظيم الإحساس باللمعان. `niacinamide_shine` [standard]
  - مرطبات خفيفة زي الجليسرين — ترطيب من غير قوام تقيل. `humectant_light` [standard]

### moisturizers_barrier × dry (ar)

- **why:** بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - مرطب فيه سيراميدات أو بانثينول — بيدعم إحساس نعومة البشرة. `ceramides` [standard]
  - هيالورونيك أسيد / جليسرين — يسحب الرطوبة للطبقة السطحية. `ha_glycerin` [standard]
  - قوام كريمي أو بلسم — بيحبس الترطيب أحسن للبشرة الجافة. `texture_cream_balm` [standard]
  - مرطب يناسب نوع بشرتك — بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم. `moisturizer_match` [standard]
  - طبقة مرطب بعد السيروم — بيحبس الترطيب أحسن. `layer_after_serum` [standard]

### moisturizers_barrier × combination (ar)

- **why:** بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free` [standard]
  - مرطب فيه سيراميدات أو بانثينول — بيدعم إحساس نعومة البشرة. `ceramides` [standard]
  - مرطب متوازن القوام — لا تقيل أوي ولا خفيف زيادة. `moisturizer_balanced` [standard]
  - مرطب يناسب نوع بشرتك — بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم. `moisturizer_match` [standard]
  - طبقة مرطب بعد السيروم — بيحبس الترطيب أحسن. `layer_after_serum` [standard]

### moisturizers_barrier × normal (ar)

- **why:** بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - مرطب فيه سيراميدات أو بانثينول — بيدعم إحساس نعومة البشرة. `ceramides` [standard]
  - مرطب يناسب نوع بشرتك — بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم. `moisturizer_match` [standard]
  - طبقة مرطب بعد السيروم — بيحبس الترطيب أحسن. `layer_after_serum` [standard]
  - ترطيب بسيط ثابت — روتين هادي من غير تعقيد. `hydration_simple` [standard]
  - جليسرين أو هيالورونيك — ترطيب يومي واضح. `ha_glycerin_normal` [standard]

### moisturizers_barrier × sensitive (ar)

- **why:** بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free` [standard]
  - مرطب فيه سيراميدات أو بانثينول — بيدعم إحساس نعومة البشرة. `ceramides` [standard]
  - اختبار بقعة صغيرة أولًا — جرّبي على مساحة صغيرة قبل الاستخدام الكامل. `patch_test` [standard]
  - مرطب يناسب نوع بشرتك — بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم. `moisturizer_match` [standard]
  - طبقة مرطب بعد السيروم — بيحبس الترطيب أحسن. `layer_after_serum` [standard]

### moisturizers_barrier × unknown (ar)

- **why:** بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free` [standard]
  - مرطب فيه سيراميدات أو بانثينول — بيدعم إحساس نعومة البشرة. `ceramides` [standard]
  - مرطب يناسب نوع بشرتك — بيرطّب الطبقة السطحية وبيقلل إحساس الشد على مدار اليوم. `moisturizer_match` [standard]
  - طبقة مرطب بعد السيروم — بيحبس الترطيب أحسن. `layer_after_serum` [standard]
  - ترطيب مناسب لنوع بشرتك — اختاري قوام مريح ليكي. `hydration_suited` [standard]

### sun_care × oily (ar)

- **why:** التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - واقي شمس يومي SPF 30 أو أعلى — التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة. `spf30` [standard]
  - واقي شمس واسع الطيف مع حماية UVA — يغطي UVA و UVB حسب المكتوب على العبوة. `broad_spectrum` [standard]
  - قوام جل أو فلويد خفيف — أسهل تلبسيه كل يوم من غير إحساس ثقل. `sunscreen_fluid` [standard]
  - قوام ترتاحي بيه كل يوم — الاستمرار أهم من القوام التقيل. `texture_daily` [standard]
  - إعادة وضع في النهار لو هتكوني برّه — حسب تعليمات العبوة. `reapply_outdoors` [standard]

### sun_care × dry (ar)

- **why:** التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - واقي شمس يومي SPF 30 أو أعلى — التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة. `spf30` [standard]
  - واقي شمس واسع الطيف مع حماية UVA — يغطي UVA و UVB حسب المكتوب على العبوة. `broad_spectrum` [standard]
  - قوام كريمي مريح — أقل عرضة يحسّس بجفاف بعد الاستخدام. `sunscreen_creamy` [standard]
  - قوام ترتاحي بيه كل يوم — الاستمرار أهم من القوام التقيل. `texture_daily` [standard]
  - إعادة وضع في النهار لو هتكوني برّه — حسب تعليمات العبوة. `reapply_outdoors` [standard]

### sun_care × combination (ar)

- **why:** التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - واقي شمس يومي SPF 30 أو أعلى — التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة. `spf30` [standard]
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free` [standard]
  - واقي شمس واسع الطيف مع حماية UVA — يغطي UVA و UVB حسب المكتوب على العبوة. `broad_spectrum` [standard]
  - قوام ترتاحي بيه كل يوم — الاستمرار أهم من القوام التقيل. `texture_daily` [standard]
  - إعادة وضع في النهار لو هتكوني برّه — حسب تعليمات العبوة. `reapply_outdoors` [standard]

### sun_care × normal (ar)

- **why:** التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - واقي شمس يومي SPF 30 أو أعلى — التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة. `spf30` [standard]
  - واقي شمس واسع الطيف مع حماية UVA — يغطي UVA و UVB حسب المكتوب على العبوة. `broad_spectrum` [standard]
  - قوام ترتاحي بيه كل يوم — الاستمرار أهم من القوام التقيل. `texture_daily` [standard]
  - إعادة وضع في النهار لو هتكوني برّه — حسب تعليمات العبوة. `reapply_outdoors` [standard]
  - واقي شمس يومي بقوام ترتاحي بيه — الاستمرار أهم من القوام التقيل. `sunscreen_daily_habit` [standard]

### sun_care × sensitive (ar)

- **why:** التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free` [standard]
  - واقي شمس يومي SPF 30 أو أعلى — التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة. `spf30` [standard]
  - واقي شمس واسع الطيف مع حماية UVA — يغطي UVA و UVB حسب المكتوب على العبوة. `broad_spectrum` [standard]
  - صيغة مناسبة للبشرة الحساسة — أقل عرضة تهيّج مع الاستخدام اليومي. `sunscreen_sensitive` [standard]
  - اختبار بقعة صغيرة أولًا — جرّبي على مساحة صغيرة قبل الاستخدام الكامل. `patch_test` [standard]

### sun_care × unknown (ar)

- **why:** التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - واقي شمس يومي SPF 30 أو أعلى — التعرّض للأشعة فوق البنفسجية (UV) هو محرّك أساسي للبقع وبهتان البشرة. `spf30` [standard]
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free` [standard]
  - واقي شمس واسع الطيف مع حماية UVA — يغطي UVA و UVB حسب المكتوب على العبوة. `broad_spectrum` [standard]
  - قوام ترتاحي بيه كل يوم — الاستمرار أهم من القوام التقيل. `texture_daily` [standard]
  - إعادة وضع في النهار لو هتكوني برّه — حسب تعليمات العبوة. `reapply_outdoors` [standard]

### eye_care × oily (ar)

- **why:** المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - كريم عين لطيف بدون عطور قوية — المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج. `eye_cream_gentle` [standard]
  - قوام خفيف حول العين — المنطقة دي أرق من باقي الوجه. `eye_texture_light` [standard]
  - من غير عطور قوية — العطور ممكن تهيّج حوالين العين. `fragrance_free` [standard]

### eye_care × dry (ar)

- **why:** المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - هيالورونيك أسيد / جليسرين — يسحب الرطوبة للطبقة السطحية. `ha_glycerin` [standard]
  - قوام كريمي أغنى حول العين — بيرطّب المنطقة الأرق من غير ريحة قوية. `eye_richer` [standard]
  - كريم عين لطيف بدون عطور قوية — المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج. `eye_cream_gentle` [standard]
  - قوام خفيف حول العين — المنطقة دي أرق من باقي الوجه. `eye_texture_light` [standard]
  - من غير عطور قوية — العطور ممكن تهيّج حوالين العين. `fragrance_free` [standard]

### eye_care × combination (ar)

- **why:** المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free` [standard]
  - كريم عين لطيف بدون عطور قوية — المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج. `eye_cream_gentle` [standard]
  - قوام خفيف حول العين — المنطقة دي أرق من باقي الوجه. `eye_texture_light` [standard]

### eye_care × normal (ar)

- **why:** المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - كريم عين لطيف بدون عطور قوية — المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج. `eye_cream_gentle` [standard]
  - قوام خفيف حول العين — المنطقة دي أرق من باقي الوجه. `eye_texture_light` [standard]
  - من غير عطور قوية — العطور ممكن تهيّج حوالين العين. `fragrance_free` [standard]
  - قائمة مكوّنات قصيرة نسبيًا — أسهل تتابعي اللي بيناسبك. `short_list` [standard]

### eye_care × sensitive (ar)

- **why:** المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free` [standard]
  - اختبار بقعة صغيرة أولًا — جرّبي على مساحة صغيرة قبل الاستخدام الكامل. `patch_test` [standard]
  - كريم عين لطيف بدون عطور قوية — المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج. `eye_cream_gentle` [standard]
  - قوام خفيف حول العين — المنطقة دي أرق من باقي الوجه. `eye_texture_light` [standard]

### eye_care × unknown (ar)

- **why:** المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free` [standard]
  - كريم عين لطيف بدون عطور قوية — المنطقة دي أرق، فالصيغ الهادية أقل عرضة تهيّج. `eye_cream_gentle` [standard]
  - قوام خفيف حول العين — المنطقة دي أرق من باقي الوجه. `eye_texture_light` [standard]
  - قائمة مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الشراء. `clear_on_pack` [standard]

### masks_extras × oily (ar)

- **why:** بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - ماسك مرطّب أو مهدّئ من وقت للتاني — بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله. `mask_occasional` [standard]
  - اشطفي كويس بعد الماسك — عشان مفيش بقايا تهيّج. `rinse_mask` [standard]
  - ماسك طيني لطيف من وقت للتاني — للتوازن من غير ما ينشّف زيادة. `mask_light_clay` [standard]

### masks_extras × dry (ar)

- **why:** بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - ماسك مرطّب أو مهدّئ من وقت للتاني — بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله. `mask_occasional` [standard]
  - اشطفي كويس بعد الماسك — عشان مفيش بقايا تهيّج. `rinse_mask` [standard]
  - قوام مريح على بشرتك — من غير إحساس ثقل أو شد زيادة. `floor_texture` [standard]

### masks_extras × combination (ar)

- **why:** بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — أقل تهيّج للمناطق الحساسة. `fragrance_free` [standard]
  - ماسك مرطّب أو مهدّئ من وقت للتاني — بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله. `mask_occasional` [standard]
  - اشطفي كويس بعد الماسك — عشان مفيش بقايا تهيّج. `rinse_mask` [standard]

### masks_extras × normal (ar)

- **why:** بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - ماسك مرطّب أو مهدّئ من وقت للتاني — بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله. `mask_occasional` [standard]
  - اشطفي كويس بعد الماسك — عشان مفيش بقايا تهيّج. `rinse_mask` [standard]
  - قائمة مكوّنات قصيرة نسبيًا — أسهل تتابعي اللي بيناسبك. `short_list` [standard]

### masks_extras × sensitive (ar)

- **why:** بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور / بارفان — العطور من أشهر مهيجات البشرة الحساسة. `fragrance_free` [standard]
  - اختبار بقعة صغيرة أولًا — جرّبي على مساحة صغيرة قبل الاستخدام الكامل. `patch_test` [standard]
  - ماسك مرطّب أو مهدّئ من وقت للتاني — بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله. `mask_occasional` [standard]
  - اشطفي كويس بعد الماسك — عشان مفيش بقايا تهيّج. `rinse_mask` [standard]

### masks_extras × unknown (ar)

- **why:** بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله.
- **scan_next:** لما تلاقي منتج مناسب، امسحيه في التطبيق قبل ما تضيفه للروتين.
- **look_for:**
  - خالي من العطور إن أمكن — العطور ممكن تهيّج بعض البشرات. `fragrance_free` [standard]
  - ماسك مرطّب أو مهدّئ من وقت للتاني — بيكمّل الروتين اليومي في أيام الراحة من غير ما يبدّله. `mask_occasional` [standard]
  - اشطفي كويس بعد الماسك — عشان مفيش بقايا تهيّج. `rinse_mask` [standard]
  - قائمة مكوّنات واضحة على العبوة — عشان تقدري تفحصيها قبل الشراء. `clear_on_pack` [standard]

