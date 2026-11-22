import logging
import os
from typing import Generator

from sqlmodel import Session, SQLModel, create_engine, select

from models import (  # noqa: F401 — imported so SQLModel metadata registers tables
    ChatMessage,
    CoinTransaction,
    FaceScan,
    FeatureUsage,
    MenstrualCycle,
    MissingProduct,
    PaymentOrder,
    PointsBalance,
    PointsLedger,
    PointsRule,
    Product,
    ProductCatalogEntry,
    PromoRedemption,
    Reward,
    RewardRedemption,
    RoutineDailyCompletion,
    ScanConflict,
    ScanEvent,
    ScanHistory,
    SkinProfile,
    User,
    UserCourse,
    UserLatestRoutine,
    UserProgress,
)

logger = logging.getLogger(__name__)

DEFAULT_SQLITE_URL = "sqlite:///nadara.db"


def _resolve_database_url() -> str:
    """
    Production (Railway/Render): reads DATABASE_URL from environment.
    Local development: falls back to SQLite when DATABASE_URL is not set.
    """
    database_url = os.getenv("DATABASE_URL", DEFAULT_SQLITE_URL)

    # Some hosts provide postgres:// — SQLAlchemy expects postgresql://
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)

    return database_url


DATABASE_URL = _resolve_database_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine_kwargs: dict = {"pool_pre_ping": True}
if IS_SQLITE:
    engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(DATABASE_URL, **engine_kwargs)


def create_db_and_tables() -> None:
    """Create all tables defined in models.py."""
    SQLModel.metadata.create_all(engine)
    ok1, failed1 = _apply_lightweight_migrations()
    _backfill_product_categories()
    _dedupe_feature_usage()
    ok2, failed2 = _apply_index_and_constraint_migrations()
    logger.info("migrations ok=%s failed=%s", ok1 + ok2, failed1 + failed2)
    _seed_points_data()


def _backfill_product_categories() -> None:
    """PROMPT 42A — idempotent legacy→canonical product_category rewrite."""
    from lib.services.routine_taxonomy import backfill_scan_product_categories

    with Session(engine) as session:
        try:
            backfill_scan_product_categories(session)
        except Exception:
            pass


def _seed_points_data() -> None:
    """Idempotent seed of points_rule + placeholder rewards + EN backfill.

    PROMPT 30E: existing production reward rows that predate title_en /
    description_en get English filled by stable Arabic title on startup;
    non-empty English values are never overwritten.
    """
    from lib.services.points_service import (
        backfill_reward_english,
        seed_points_rules,
        seed_rewards_placeholders,
    )

    with Session(engine) as session:
        try:
            seed_points_rules(session)
            seed_rewards_placeholders(session)
            backfill_reward_english(session)
        except Exception:
            pass


def run_migration_statements(
    statements: list[str],
    *,
    engine_=None,
    summary: bool = False,
) -> tuple[int, int]:
    """Run each statement in its own transaction; return (ok, failed).

    A failure is logged (first 80 chars + error class only) and never stops
    the remaining statements. SQLite "duplicate column" means already applied.
    """
    from sqlalchemy import text

    eng = engine_ if engine_ is not None else engine
    ok = failed = 0
    for sql in statements:
        try:
            with eng.begin() as conn:
                conn.execute(text(sql))
            ok += 1
        except Exception as exc:
            if "duplicate column" in str(exc).lower():
                ok += 1
                continue
            failed += 1
            logger.error(
                "migration failed stmt=%r error=%s", sql[:80], type(exc).__name__
            )
    if summary:
        logger.info("migrations ok=%s failed=%s", ok, failed)
    return ok, failed


def _apply_lightweight_migrations(*, engine_=None) -> tuple[int, int]:
    """Add columns introduced after initial deploy (no-op if already present)."""
    return run_migration_statements(
        lightweight_migration_statements(sqlite=IS_SQLITE), engine_=engine_
    )


def lightweight_migration_statements(*, sqlite: bool) -> list[str]:
    statements = [
        "ALTER TABLE facescan ADD COLUMN IF NOT EXISTS estimated_skin_age INTEGER DEFAULT 0",
        "ALTER TABLE skinprofile ADD COLUMN IF NOT EXISTS age_range VARCHAR DEFAULT ''",
        "ALTER TABLE skinprofile ADD COLUMN IF NOT EXISTS face_shape VARCHAR DEFAULT ''",
        "ALTER TABLE skinprofile ADD COLUMN IF NOT EXISTS undertone VARCHAR DEFAULT ''",
        "ALTER TABLE skinprofile ADD COLUMN IF NOT EXISTS season_basic VARCHAR DEFAULT ''",
        "ALTER TABLE skinprofile ADD COLUMN IF NOT EXISTS season_detailed VARCHAR DEFAULT ''",
        # PROMPT 55A — sensitivity mode + personal triggers (additive).
        "ALTER TABLE skinprofile ADD COLUMN IF NOT EXISTS sensitivity_mode VARCHAR",
        "ALTER TABLE skinprofile ADD COLUMN IF NOT EXISTS sensitivity_triggers JSON",
        "ALTER TABLE scanhistory ADD COLUMN IF NOT EXISTS recommended_alternatives JSON",
        "ALTER TABLE scanhistory ADD COLUMN IF NOT EXISTS natural_tip VARCHAR DEFAULT ''",
        "ALTER TABLE scanhistory ADD COLUMN IF NOT EXISTS ingredient_conflicts JSON",
        # PROMPT 30A — nullable so old rows stay NULL (do not backfill unknown).
        "ALTER TABLE scanhistory ADD COLUMN IF NOT EXISTS product_category VARCHAR",
        # PROMPT 41B — brand / name / user rename for history titles.
        "ALTER TABLE scanhistory ADD COLUMN IF NOT EXISTS product_brand VARCHAR",
        "ALTER TABLE scanhistory ADD COLUMN IF NOT EXISTS product_name VARCHAR",
        "ALTER TABLE scanhistory ADD COLUMN IF NOT EXISTS custom_display_name VARCHAR",
        # PROMPT 50 — ingredient provenance for history / chat honesty.
        "ALTER TABLE scanhistory ADD COLUMN IF NOT EXISTS ingredients_source VARCHAR",
        "ALTER TABLE scanhistory ADD COLUMN IF NOT EXISTS analysis_source VARCHAR",
        # PROMPT 42A — latest owned-routine chat grounding extras.
        "ALTER TABLE user_latest_routine ADD COLUMN IF NOT EXISTS goals JSON",
        "ALTER TABLE user_latest_routine ADD COLUMN IF NOT EXISTS result_summary VARCHAR DEFAULT ''",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS is_premium BOOLEAN DEFAULT FALSE",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS subscription_tier VARCHAR DEFAULT 'free'",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS subscription_expires_at TIMESTAMP",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS country VARCHAR DEFAULT 'EG'",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS country_source VARCHAR",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS country_updated_at TIMESTAMP",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS language VARCHAR DEFAULT 'ar'",
        "ALTER TABLE rewards ADD COLUMN IF NOT EXISTS title_en VARCHAR DEFAULT ''",
        "ALTER TABLE rewards ADD COLUMN IF NOT EXISTS description_en VARCHAR DEFAULT ''",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS email_verified BOOLEAN DEFAULT FALSE",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS verification_token VARCHAR",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS verification_token_expiry TIMESTAMP",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS reset_password_token VARCHAR",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS reset_password_token_expiry TIMESTAMP",
        # Account deletion de-identifies PaymentOrder rows (user_id -> NULL).
        # Additive safety: DROP NOT NULL only; never drops the column or table.
        "ALTER TABLE paymentorder ALTER COLUMN user_id DROP NOT NULL",
        # PROMPT 55A — one-time backfill only where mode is still NULL (never overwrites).
        # PROMPT 55C — medium joins high (more protective).
        "UPDATE skinprofile SET sensitivity_mode = 'all', sensitivity_triggers = '[]'::json "
        "WHERE sensitivity_mode IS NULL AND lower(coalesce(sensitivity_level, '')) "
        "IN ('high', 'medium', 'moderate', 'sensitive', 'very_sensitive', 'very-sensitive')",
        "UPDATE skinprofile SET sensitivity_mode = 'none', sensitivity_triggers = '[]'::json "
        "WHERE sensitivity_mode IS NULL",
        # PROMPT 55C — rows already backfilled by 55A as medium+none → all (idempotent).
        "UPDATE skinprofile SET sensitivity_mode = 'all', sensitivity_triggers = '[]'::json "
        "WHERE lower(coalesce(sensitivity_level, '')) IN ('medium', 'moderate') "
        "AND sensitivity_mode = 'none'",
        # Grandfather existing accounts so the verify banner only targets new signups.
        "UPDATE \"user\" SET email_verified = TRUE WHERE email_verified IS DISTINCT FROM TRUE "
        "AND verification_token IS NULL",
        # SCAN-1 MAIN — additive columns on missing_products (new tables via create_all).
        "ALTER TABLE missingproduct ADD COLUMN IF NOT EXISTS variant VARCHAR DEFAULT ''",
        "ALTER TABLE missingproduct ADD COLUMN IF NOT EXISTS country VARCHAR DEFAULT ''",
        "ALTER TABLE missingproduct ADD COLUMN IF NOT EXISTS barcode VARCHAR",
        "ALTER TABLE missingproduct ADD COLUMN IF NOT EXISTS count INTEGER DEFAULT 1",
    ]
    if sqlite:
        statements = [
            "ALTER TABLE skinprofile ADD COLUMN age_range VARCHAR DEFAULT ''",
            "ALTER TABLE skinprofile ADD COLUMN face_shape VARCHAR DEFAULT ''",
            "ALTER TABLE skinprofile ADD COLUMN undertone VARCHAR DEFAULT ''",
            "ALTER TABLE skinprofile ADD COLUMN season_basic VARCHAR DEFAULT ''",
            "ALTER TABLE skinprofile ADD COLUMN season_detailed VARCHAR DEFAULT ''",
            "ALTER TABLE skinprofile ADD COLUMN sensitivity_mode VARCHAR",
            "ALTER TABLE skinprofile ADD COLUMN sensitivity_triggers JSON",
            "ALTER TABLE scanhistory ADD COLUMN recommended_alternatives JSON",
            "ALTER TABLE scanhistory ADD COLUMN natural_tip VARCHAR DEFAULT ''",
            "ALTER TABLE scanhistory ADD COLUMN ingredient_conflicts JSON",
            "ALTER TABLE scanhistory ADD COLUMN product_category VARCHAR",
            "ALTER TABLE scanhistory ADD COLUMN product_brand VARCHAR",
            "ALTER TABLE scanhistory ADD COLUMN product_name VARCHAR",
            "ALTER TABLE scanhistory ADD COLUMN custom_display_name VARCHAR",
            "ALTER TABLE scanhistory ADD COLUMN ingredients_source VARCHAR",
            "ALTER TABLE scanhistory ADD COLUMN analysis_source VARCHAR",
            "ALTER TABLE user_latest_routine ADD COLUMN goals JSON",
            "ALTER TABLE user_latest_routine ADD COLUMN result_summary VARCHAR DEFAULT ''",
            "ALTER TABLE user ADD COLUMN is_premium BOOLEAN DEFAULT 0",
            "ALTER TABLE user ADD COLUMN subscription_tier VARCHAR DEFAULT 'free'",
            "ALTER TABLE user ADD COLUMN subscription_expires_at DATETIME",
            "ALTER TABLE user ADD COLUMN country VARCHAR DEFAULT 'EG'",
            "ALTER TABLE user ADD COLUMN country_source VARCHAR",
            "ALTER TABLE user ADD COLUMN country_updated_at DATETIME",
            "ALTER TABLE user ADD COLUMN language VARCHAR DEFAULT 'ar'",
            "ALTER TABLE rewards ADD COLUMN title_en VARCHAR DEFAULT ''",
            "ALTER TABLE rewards ADD COLUMN description_en VARCHAR DEFAULT ''",
            "ALTER TABLE user ADD COLUMN email_verified BOOLEAN DEFAULT 0",
            "ALTER TABLE user ADD COLUMN verification_token VARCHAR",
            "ALTER TABLE user ADD COLUMN verification_token_expiry DATETIME",
            "ALTER TABLE user ADD COLUMN reset_password_token VARCHAR",
            "ALTER TABLE user ADD COLUMN reset_password_token_expiry DATETIME",
            "ALTER TABLE facescan ADD COLUMN estimated_skin_age INTEGER DEFAULT 0",
            "UPDATE skinprofile SET sensitivity_mode = 'all', sensitivity_triggers = '[]' "
            "WHERE sensitivity_mode IS NULL AND lower(ifnull(sensitivity_level, '')) "
            "IN ('high', 'medium', 'moderate', 'sensitive', 'very_sensitive', 'very-sensitive')",
            "UPDATE skinprofile SET sensitivity_mode = 'none', sensitivity_triggers = '[]' "
            "WHERE sensitivity_mode IS NULL",
            # PROMPT 55C — rows already backfilled by 55A as medium+none → all (idempotent).
            "UPDATE skinprofile SET sensitivity_mode = 'all', sensitivity_triggers = '[]' "
            "WHERE lower(ifnull(sensitivity_level, '')) IN ('medium', 'moderate') "
            "AND sensitivity_mode = 'none'",
            "UPDATE user SET email_verified = 1 WHERE email_verified = 0 AND verification_token IS NULL",
            "ALTER TABLE missingproduct ADD COLUMN variant VARCHAR DEFAULT ''",
            "ALTER TABLE missingproduct ADD COLUMN country VARCHAR DEFAULT ''",
            "ALTER TABLE missingproduct ADD COLUMN barcode VARCHAR",
            "ALTER TABLE missingproduct ADD COLUMN count INTEGER DEFAULT 1",
        ]
    return statements


def _dedupe_feature_usage() -> None:
    """Merge any (user_id, feature_key, period_key) duplicates created by
    the pre-fix read-then-write race, summing their counts into one row,
    before the unique constraint migration below can be applied."""
    from models import FeatureUsage

    with Session(engine) as session:
        rows = session.exec(select(FeatureUsage)).all()
        groups: dict[tuple, list] = {}
        for row in rows:
            key = (row.user_id, row.feature_key, row.period_key)
            groups.setdefault(key, []).append(row)

        changed = False
        for group_rows in groups.values():
            if len(group_rows) <= 1:
                continue
            group_rows.sort(key=lambda r: r.usage_id or 0)
            survivor = group_rows[-1]
            survivor.count = sum(int(r.count or 0) for r in group_rows)
            session.add(survivor)
            for extra in group_rows[:-1]:
                session.delete(extra)
            changed = True

        if changed:
            session.commit()


def _apply_index_and_constraint_migrations() -> tuple[int, int]:
    """Add the composite index / unique constraint for existing databases
    that were created before these were added to the models (no-op if
    already present)."""
    if IS_SQLITE:
        statements = [
            "CREATE INDEX IF NOT EXISTS ix_scan_history_user_id_scan_date "
            "ON scanhistory (user_id, scan_date)",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_feature_usage_period "
            "ON featureusage (user_id, feature_key, period_key)",
            "CREATE INDEX IF NOT EXISTS ix_coin_transactions_user_id_created_at "
            "ON coin_transactions (user_id, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_chat_messages_user_id_created_at "
            "ON chat_messages (user_id, created_at)",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_points_ledger_user_idempotency "
            "ON points_ledger (user_id, idempotency_key)",
            "CREATE INDEX IF NOT EXISTS ix_points_ledger_user_id_created_at "
            "ON points_ledger (user_id, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_points_ledger_user_id_day_key "
            "ON points_ledger (user_id, day_key)",
            "CREATE INDEX IF NOT EXISTS ix_points_ledger_event_type_day_key "
            "ON points_ledger (event_type, day_key)",
        ]
    else:
        statements = [
            "CREATE INDEX IF NOT EXISTS ix_scan_history_user_id_scan_date "
            "ON scanhistory (user_id, scan_date)",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_feature_usage_period "
            "ON featureusage (user_id, feature_key, period_key)",
            "CREATE INDEX IF NOT EXISTS ix_coin_transactions_user_id_created_at "
            "ON coin_transactions (user_id, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_chat_messages_user_id_created_at "
            "ON chat_messages (user_id, created_at)",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_points_ledger_user_idempotency "
            "ON points_ledger (user_id, idempotency_key)",
            "CREATE INDEX IF NOT EXISTS ix_points_ledger_user_id_created_at "
            "ON points_ledger (user_id, created_at)",
            "CREATE INDEX IF NOT EXISTS ix_points_ledger_user_id_day_key "
            "ON points_ledger (user_id, day_key)",
            "CREATE INDEX IF NOT EXISTS ix_points_ledger_event_type_day_key "
            "ON points_ledger (event_type, day_key)",
        ]

    return run_migration_statements(statements)


def get_session() -> Generator[Session, None, None]:
    """FastAPI dependency — yields a DB session and closes it after the request."""
    with Session(engine) as session:
        yield session
