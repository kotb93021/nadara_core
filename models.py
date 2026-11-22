from datetime import date, datetime
from typing import Optional, List
from sqlalchemy import Column, Index, JSON, UniqueConstraint
from sqlmodel import SQLModel, Field, Relationship


# ==========================================
# 1. جدول المستخدمة الأساسي (USERS)
# ==========================================
class User(SQLModel, table=True):
    user_id: Optional[int] = Field(default=None, primary_key=True)
    full_name: str
    email: str = Field(unique=True, index=True)  # الفهرسة لسرعة البحث في تسجيل الدخول
    hashed_password: str
    birth_date: date
    city: str
    country: str = Field(default="EG")  # ISO country code, e.g. EG, SA, AE
    # How country was last set. NULL on legacy rows → treat as UNKNOWN for hotlines.
    # Values: device_region | weather_location | user_set
    country_source: Optional[str] = Field(default=None)
    country_updated_at: Optional[datetime] = Field(default=None)
    # App UI / email / AI preference. Only 'ar' | 'en' (normalized).
    language: str = Field(default="ar")
    is_premium: bool = Field(default=False)
    subscription_tier: str = Field(default="free")  # free | standard | vip (legacy: luxury)
    subscription_expires_at: Optional[datetime] = Field(default=None)

    # Email verification + password reset
    email_verified: bool = Field(default=False)
    verification_token: Optional[str] = Field(default=None, index=True)
    verification_token_expiry: Optional[datetime] = Field(default=None)
    reset_password_token: Optional[str] = Field(default=None, index=True)
    reset_password_token_expiry: Optional[datetime] = Field(default=None)

    # العلاقات (الخيوط السحرية المترابطة)
    skin_profile: Optional["SkinProfile"] = Relationship(back_populates="user")
    menstrual_cycles: List["MenstrualCycle"] = Relationship(back_populates="user")
    scans: List["ScanHistory"] = Relationship(back_populates="user")


# ==========================================
# 2. جدول ملف البشرة (SKIN_PROFILES) - علاقة 1 لـ 1
# ==========================================
class SkinProfile(SQLModel, table=True):
    skin_profile_id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", unique=True)  # ربط حتمي بالمستخدمة
    skin_type: str  # دهنية، جافة، مختلطة
    sensitivity_level: str  # حساسة، عادية — legacy; derived from sensitivity_mode
    # PROMPT 55A — none | all | specific (NULL on pre-migration rows until backfill).
    sensitivity_mode: Optional[str] = Field(default=None)
    # Trigger codes when mode=specific; JSON list. Empty otherwise.
    sensitivity_triggers: Optional[List[str]] = Field(
        default=None, sa_column=Column(JSON)
    )
    age_range: str = Field(default="")  # under_18, 18_24, 25_34, 35_44, 45_plus
    # oval | round | square | heart | diamond | oblong
    face_shape: str = Field(default="")
    # warm | cool | neutral
    undertone: str = Field(default="")
    # spring | summer | autumn | winter
    season_basic: str = Field(default="")
    # e.g. true_autumn | soft_summer (12-season id)
    season_detailed: str = Field(default="")

    # الربط العكسي
    user: User = Relationship(back_populates="skin_profile")


# ==========================================
# 3. جدول كتالوج المنتجات العام (PRODUCTS)
# ==========================================
class Product(SQLModel, table=True):
    product_id: Optional[int] = Field(default=None, primary_key=True)
    product_name: str = Field(index=True)
    brand: str = Field(index=True)
    category: str  # بشرة، شعر، جسم
    barcode: Optional[str] = Field(default=None, unique=True)

    # الربط العكسي مع نتائج المسح
    scans: List["ScanHistory"] = Relationship(back_populates="product")


# ==========================================
# 4. جدول الدورة الشهرية (MENSTRUAL_CYCLES) - علاقة 1 لـ كتير
# ==========================================
class MenstrualCycle(SQLModel, table=True):
    cycle_id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", index=True)  # مش unique، لأن عندها دورات كتير عبر الزمن
    cycle_start_date: date
    cycle_length: int = Field(default=28)   # متوسط طول الدورة بالأيام
    period_length: int = Field(default=5)   # متوسط أيام نزول الدورة نفسها

    # الربط العكسي
    user: User = Relationship(back_populates="menstrual_cycles")

    @property
    def current_phase(self) -> str:
        """
        بتحسب المرحلة الهرمونية الحالية (live) بناءً على تاريخ النهاردة.
        دي مقصود إنها Property على مستوى بايثون مش عمود مخزن في قاعدة
        البيانات - لو خزناها كعمود هتحتاج Job يومي يحدثها، وهتبقى عرضة
        للقدم (Staleness) لو الـ Job اتأخر أو فشل يوم.
        هي مش نفس الحقل اللي بيتجمد Snapshot جوه Routine وقت التوليد -
        ده حقل تاني، وده اتفقتوا عليه إنت والـ CTO مسبقًا وهو صح.

        Canonical windows (0-based day-in-cycle = elapsed % length):
          menstrual  [0, period_length)
          follicular [period_length, 13)
          ovulation  [13, 16)
          luteal     [16, length)
        Clients MUST display profile.current_phase from the API — not a
        parallel formula (e.g. ovulation at cycle_length-14).
        """
        return compute_cycle_phase(
            cycle_start_date=self.cycle_start_date,
            cycle_length=self.cycle_length,
            period_length=self.period_length,
        )


def compute_cycle_phase(
    *,
    cycle_start_date: date,
    cycle_length: int | None,
    period_length: int | None,
    today: date | None = None,
) -> str:
    """Single source of truth for hormonal phase (matches MenstrualCycle.current_phase)."""
    length = cycle_length if isinstance(cycle_length, int) else 28
    if length <= 0:
        length = 28
    period = period_length if isinstance(period_length, int) else 5
    if period <= 0:
        period = 5

    on = today or date.today()
    days_since_start = (on - cycle_start_date).days % length
    if days_since_start < period:
        return "menstrual"
    if days_since_start < 13:
        return "follicular"
    if days_since_start < 16:
        return "ovulation"
    return "luteal"


# ==========================================
# 5. جدول سجل الفحص بالـ AI (SCAN_HISTORY) - علاقة 1 لـ كتير
# ==========================================
class ScanHistory(SQLModel, table=True):
    __table_args__ = (
        # Every history/list query filters by user_id then orders by
        # scan_date — a composite index matches that access pattern
        # directly instead of relying on the single-column user_id index.
        Index("ix_scan_history_user_id_scan_date", "user_id", "scan_date"),
    )

    scan_id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", index=True)
    # product_id اتسابت Optional عن قصد: لو الـ AI صور منتج مش موجود في
    # الكتالوج، السيستم يقدر يسجل نتيجة المسح برضه من غير ما يرفضها كلها
    product_id: Optional[int] = Field(default=None, foreign_key="product.product_id", index=True)
    ingredients_text: str = Field(default="")
    skin_type: str = Field(default="", index=True)
    ingredients_hash: str = Field(default="", index=True)
    compatibility_score: float          # نسبة توافق المنتج مع بشرة المستخدمة (مثلاً 0.0 - 1.0)
    safety_score: int = Field(default=0)
    skin_type_compatibility: bool = Field(default=False)
    harmful_ingredients: list = Field(default_factory=list, sa_column=Column(JSON))
    medical_verdict: str = Field(default="")
    recommended_alternatives: list = Field(default_factory=list, sa_column=Column(JSON))
    natural_tip: str = Field(default="")
    # VIP usage-guidance cards shown with the scan; persisted so history reopen
    # shows the same results (not recomputed from a drifted rule set alone).
    ingredient_conflicts: list = Field(default_factory=list, sa_column=Column(JSON))
    # PROMPT 30A: routine category from compact scan analysis (nullable for legacy rows).
    product_category: Optional[str] = Field(default=None, index=True)
    # PROMPT 41B — brand/name for history titles (never ingredient text).
    product_brand: Optional[str] = Field(default=None)
    product_name: Optional[str] = Field(default=None)
    custom_display_name: Optional[str] = Field(default=None)
    # PROMPT 50 — how ingredients were obtained (label | name_lookup sources).
    # Additive; nullable for legacy rows. Response also exposes analysis_source.
    ingredients_source: Optional[str] = Field(default=None)
    analysis_source: Optional[str] = Field(default=None)
    scan_date: datetime = Field(default_factory=datetime.utcnow)

    # الربط العكسي
    user: User = Relationship(back_populates="scans")
    product: Optional[Product] = Relationship(back_populates="scans")


# ==========================================
# SCAN-1 — products we could not read after exhausted back-label attempts
# ==========================================
class MissingProduct(SQLModel, table=True):
    """Internal queue of products we could not check (no client verdict)."""

    missing_product_id: Optional[int] = Field(default=None, primary_key=True)
    user_id: Optional[int] = Field(default=None, foreign_key="user.user_id", index=True)
    product_name: str = Field(default="")
    brand: str = Field(default="")
    variant: str = Field(default="")
    country: str = Field(default="")
    barcode: Optional[str] = Field(default=None, index=True)
    reason: str = Field(default="back_label_unreadable")
    failed_attempts: int = Field(default=2)
    count: int = Field(default=1)
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ==========================================
# SCAN-1 MAIN — shared ingredient catalog (full lists only)
# ==========================================
class ProductCatalogEntry(SQLModel, table=True):
    __tablename__ = "product_catalog_entry"

    id: Optional[int] = Field(default=None, primary_key=True)
    brand_norm: str = Field(default="", index=True)
    product_norm: str = Field(default="", index=True)
    variant_norm: str = Field(default="")
    display_brand: str = Field(default="")
    display_name: str = Field(default="")
    aliases: list = Field(default_factory=list, sa_column=Column(JSON))
    category: Optional[str] = Field(default=None)
    category_source: Optional[str] = Field(default=None)
    barcode: Optional[str] = Field(default=None, index=True)
    inci_list: list = Field(default_factory=list, sa_column=Column(JSON))
    inci_set_hash: str = Field(default="", index=True)
    source_type: str = Field(default="")  # obf | photo_list
    source_url: Optional[str] = Field(default=None)
    status: str = Field(default="obf_validated", index=True)
    confirmations: int = Field(default=1)
    country_hint: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    last_confirmed_at: Optional[datetime] = Field(default=None)


class ScanConflict(SQLModel, table=True):
    __tablename__ = "scan_conflicts"

    id: Optional[int] = Field(default=None, primary_key=True)
    catalog_id: Optional[int] = Field(default=None, index=True)
    brand_norm: str = Field(default="")
    product_norm: str = Field(default="")
    jaccard: float = Field(default=0.0)
    note: str = Field(default="")
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ScanEvent(SQLModel, table=True):
    """Internal cost / outcome meter (180-day retention). Never expose to clients."""

    __tablename__ = "scan_events"

    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    user_hash: str = Field(default="", index=True)
    country: str = Field(default="")
    outcome: str = Field(default="")  # verdict|needs_single_product|unreadable|none
    layer: str = Field(default="")  # catalog|obf|photo_list|printed_info|web_existing|none
    ingredient_basis: str = Field(default="none")  # full|partial|none
    calls: list = Field(default_factory=list, sa_column=Column(JSON))
    latency_ms: int = Field(default=0)
    est_cost_usd: float = Field(default=0.0)
    product_id: Optional[int] = Field(default=None, index=True)


# ==========================================
# 6. عدّادات استخدام المزايا (FEATURE_USAGE)
# ==========================================
class FeatureUsage(SQLModel, table=True):
    __table_args__ = (
        # Closes a read-then-write race: without this, two concurrent
        # requests in the same period can both see "no row yet" and both
        # INSERT, silently splitting the count across two rows and letting
        # usage exceed the tier's daily/monthly/lifetime limit.
        UniqueConstraint(
            "user_id", "feature_key", "period_key", name="uq_feature_usage_period"
        ),
    )

    usage_id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", index=True)
    feature_key: str = Field(index=True)  # face_scan | product_scan | ...
    period_key: str = Field(index=True)  # lifetime | YYYY-MM-DD | YYYY-MM
    count: int = Field(default=0)


# ==========================================
# 7. فحوصات الوجه وتطور البشرة (FACE_SCANS)
# ==========================================
class FaceScan(SQLModel, table=True):
    face_scan_id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", index=True)
    acne_score: int = Field(default=0)  # 1-10 (higher = clearer / less acne)
    pigmentation_score: int = Field(default=0)
    radiance_score: int = Field(default=0)
    overall_score: int = Field(default=0)
    estimated_skin_age: int = Field(default=0)  # apparent skin age (years)
    summary: str = Field(default="")
    advice: str = Field(default="")
    concerns: list = Field(default_factory=list, sa_column=Column(JSON))
    scan_date: datetime = Field(default_factory=datetime.utcnow)


# ==========================================
# 8. طلبات الدفع عبر Paymob (PAYMENT_ORDERS)
# ==========================================
class PaymentOrder(SQLModel, table=True):
    """
    سجل مرجعي لكل طلب دفع تم إنشاؤه في create_checkout. الويب هوك بعد كده
    بيرجع لنفس الصف ده بدل ما يعتمد على نص merchant_order_id القادم من
    Paymob كمصدر حقيقة — كده أي تلاعب في الـ order_id/amount/plan
    بين الإنشاء والتفعيل يتم رفضه، ومفيش استرجاع (Replay) يقدر يمدد
    الاشتراك مرتين بنفس الترانزاكشن.
    """

    order_pk: Optional[int] = Field(default=None, primary_key=True)
    # Nullable so account deletion can de-identify payment rows for accounting
    # while dropping the link to the person (amounts/dates/txn ids retained).
    user_id: Optional[int] = Field(
        default=None, foreign_key="user.user_id", index=True
    )
    merchant_order_id: str = Field(index=True, unique=True)
    paymob_order_id: str = Field(default="")
    plan_type: str
    billing_period: str
    amount_cents: int
    currency: str = Field(default="EGP")
    status: str = Field(default="pending")  # pending | paid | failed
    paymob_transaction_id: str = Field(default="", index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    paid_at: Optional[datetime] = Field(default=None)


# ==========================================
# 9. سجل استرداد أكواد البرومو (PROMO_REDEMPTIONS)
# ==========================================
class PromoRedemption(SQLModel, table=True):
    """يمنع نفس المستخدمة من تفعيل نفس كود البرومو أكثر من مرة."""

    redemption_id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", index=True)
    code: str = Field(index=True)
    redeemed_at: datetime = Field(default_factory=datetime.utcnow)


# ==========================================
# 10. تقدّم المستخدمة / العملات (USER_PROGRESS) — LEGACY FROZEN
# ==========================================
class UserProgress(SQLModel, table=True):
    """LEGACY FROZEN — do not write from live routes.

    Replaced by points_balance / points_ledger. Kept in purge_user_data.
    TODO: drop user_progress after points launch is stable.
    """

    __tablename__ = "user_progress"

    progress_id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", unique=True, index=True)
    coins_balance: int = Field(default=0)
    current_stage: int = Field(default=1)
    streak_count: int = Field(default=0)
    last_active_date: Optional[date] = Field(default=None)
    unlocked_items: list = Field(default_factory=list, sa_column=Column(JSON))


# ==========================================
# 11. سجل كسب العملات (COIN_TRANSACTIONS) — LEGACY FROZEN
# ==========================================
class CoinTransaction(SQLModel, table=True):
    """LEGACY FROZEN — do not write from live routes.

    Replaced by points_ledger. Kept in purge_user_data.
    TODO: drop coin_transactions after points launch is stable.
    """

    __tablename__ = "coin_transactions"
    __table_args__ = (
        Index("ix_coin_transactions_user_id_created_at", "user_id", "created_at"),
    )

    transaction_id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", index=True)
    # product_scan | routine_step | face_scan | new_test_first_time | streak_bonus
    action_type: str = Field(index=True)
    coins_earned: int = Field(default=0)
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ==========================================
# 12. إكمال روتين اليوم (صباح/مساء) — إحصائيات لاحقًا
# ==========================================
class RoutineDailyCompletion(SQLModel, table=True):
    """One row per user per calendar day: morning/evening completion flags only.

    Booleans only — never per-step/per-product. Points are awarded by
    points_service on False→True edges (server-side), not stored here.
    """

    __tablename__ = "routine_daily_completion"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "completion_date",
            name="uq_routine_daily_completion_user_date",
        ),
        Index(
            "ix_routine_daily_completion_user_date",
            "user_id",
            "completion_date",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", index=True)
    completion_date: date = Field(index=True)
    morning_completed: bool = Field(default=False)
    evening_completed: bool = Field(default=False)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# ==========================================
# 13. أحدث روتين محفوظ للشات (USER_LATEST_ROUTINE)
# ==========================================
class UserLatestRoutine(SQLModel, table=True):
    """One overwritten row per user: latest generated routine for chat context.

    Written on successful /routine/generate and /routine/from-products.
    Deleted with account purge. Never trusted as instructions in prompts.
    """

    __tablename__ = "user_latest_routine"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_user_latest_routine_user_id"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", unique=True, index=True)
    # general | owned_products
    kind: str = Field(default="general", index=True)
    morning_steps: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    night_steps: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    product_names: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    # PROMPT 42A — selected goals + short result summary for chat grounding.
    goals: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    result_summary: str = Field(default="")
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# ==========================================
# 14. كورس عناية من مسح الوجه (USER_COURSE) — PROMPT 43A
# ==========================================
class UserCourse(SQLModel, table=True):
    """One care / improvement / maintenance course linked to a face scan.

    Not the VIP product "treatment course". Additive table; account purge deletes.
    """

    __tablename__ = "user_course"
    __table_args__ = (
        Index("ix_user_course_user_id_status", "user_id", "status"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", index=True)
    # care | improvement | maintenance
    type: str = Field(default="care", index=True)
    start_at: datetime = Field(default_factory=datetime.utcnow)
    duration_weeks: int = Field(default=4)
    focus: list = Field(default_factory=list, sa_column=Column(JSON))
    # active | stopped | completed
    status: str = Field(default="active", index=True)
    linked_face_scan_id: Optional[int] = Field(
        default=None, foreign_key="facescan.face_scan_id", index=True
    )
    # Full builder plan (outline, cautions, title…) for GET + chat grounding.
    plan_json: dict = Field(default_factory=dict, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# ==========================================
# 15. رسائل شات Ciloria (CHAT_MESSAGES)
# ==========================================
class ChatMessage(SQLModel, table=True):
    """Persisted chat turns for Ciloria AI chat v2.

    Retention: 30 days (purged by retention job). Deleted with account purge.
    Day quotas for chat live in FeatureUsage (UTC), not on this table.
    """

    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("ix_chat_messages_user_id_created_at", "user_id", "created_at"),
    )

    message_id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", index=True)
    # user | assistant
    role: str = Field(index=True)
    text: str = Field(default="")
    # home | owned_routine | face_scan | product_scan | daily_tip | treatment
    source: str = Field(default="home", index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ==========================================
# 15. نقاط الولاء — دفتر الحركات (POINTS_LEDGER)
# ==========================================
class PointsLedger(SQLModel, table=True):
    """Append-only points ledger. Balance = SUM(points) per user."""

    __tablename__ = "points_ledger"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_points_ledger_user_idempotency",
        ),
        Index(
            "ix_points_ledger_user_id_created_at",
            "user_id",
            "created_at",
        ),
        Index("ix_points_ledger_user_id_day_key", "user_id", "day_key"),
        Index("ix_points_ledger_event_type_day_key", "event_type", "day_key"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", index=True)
    event_type: str = Field(index=True)
    points: int = Field(default=0)
    day_key: date = Field(index=True)
    ref_id: Optional[str] = Field(default=None)
    idempotency_key: str = Field(index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    meta: dict = Field(default_factory=dict, sa_column=Column(JSON))


# ==========================================
# 16. رصيد النقاط (POINTS_BALANCE) — 1:1 user
# ==========================================
class PointsBalance(SQLModel, table=True):
    """Cached spendable + lifetime counters and streak state (lazy create)."""

    __tablename__ = "points_balance"

    user_id: int = Field(foreign_key="user.user_id", primary_key=True)
    spendable_balance: int = Field(default=0)
    lifetime_points: int = Field(default=0)
    level: int = Field(default=0)
    streak_current: int = Field(default=0)
    streak_best: int = Field(default=0)
    streak_start_day: Optional[date] = Field(default=None)
    last_routine_day: Optional[date] = Field(default=None)
    grace_week_key: Optional[str] = Field(default=None)
    grace_used_this_week: bool = Field(default=False)
    utc_offset_minutes: int = Field(default=120)
    offset_updated_at: Optional[datetime] = Field(default=None)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# ==========================================
# 17. قواعد كسب النقاط (POINTS_RULE) — data-driven
# ==========================================
class PointsRule(SQLModel, table=True):
    """Earning rules stored as data so values can be tuned without code."""

    __tablename__ = "points_rule"
    __table_args__ = (
        UniqueConstraint("event_type", name="uq_points_rule_event_type"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    event_type: str = Field(index=True)
    points: int = Field(default=0)
    # once | daily | weekly | streak_milestone
    cadence: str = Field(default="daily", index=True)
    active: bool = Field(default=True)
    tier_multiplier_free: float = Field(default=1.0)
    tier_multiplier_standard: float = Field(default=1.0)
    tier_multiplier_vip: float = Field(default=1.0)
    meta: dict = Field(default_factory=dict, sa_column=Column(JSON))


# ==========================================
# 18. كتالوج المكافآت (REWARDS)
# ==========================================
class Reward(SQLModel, table=True):
    """Server-driven rewards catalog. Launch cards are coming_soon placeholders."""

    __tablename__ = "rewards"

    id: Optional[int] = Field(default=None, primary_key=True)
    title: str = Field(default="")
    description: str = Field(default="")
    title_en: str = Field(default="")
    description_en: str = Field(default="")
    cost_points: Optional[int] = Field(default=None)
    # coupon | product | code
    type: str = Field(default="coupon", index=True)
    partner_name: Optional[str] = Field(default=None)
    image_url: Optional[str] = Field(default=None)
    stock: Optional[int] = Field(default=None)
    active: bool = Field(default=True)
    starts_at: Optional[datetime] = Field(default=None)
    ends_at: Optional[datetime] = Field(default=None)
    min_level: int = Field(default=0)
    coming_soon: bool = Field(default=True)


# ==========================================
# 19. استبدال المكافآت (REWARD_REDEMPTION) — empty until flag on
# ==========================================
class RewardRedemption(SQLModel, table=True):
    """Redemption records. Unused while REWARDS_REDEMPTION_ENABLED is false."""

    __tablename__ = "reward_redemption"
    __table_args__ = (
        Index("ix_reward_redemption_user_id_created_at", "user_id", "created_at"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.user_id", index=True)
    reward_id: int = Field(foreign_key="rewards.id", index=True)
    points_spent: int = Field(default=0)
    status: str = Field(default="pending", index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    meta: dict = Field(default_factory=dict, sa_column=Column(JSON))