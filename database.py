import os
from typing import Generator

from sqlmodel import Session, SQLModel, create_engine

from models import (
    FaceScan,
    FeatureUsage,
    MenstrualCycle,
    PaymentOrder,
    Product,
    PromoRedemption,
    ScanHistory,
    SkinProfile,
    User,
)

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
    _apply_lightweight_migrations()


def _apply_lightweight_migrations() -> None:
    """Add columns introduced after initial deploy (safe no-op if already exists)."""
    from sqlalchemy import text

    statements = [
        "ALTER TABLE skinprofile ADD COLUMN IF NOT EXISTS age_range VARCHAR DEFAULT ''",
        "ALTER TABLE scanhistory ADD COLUMN IF NOT EXISTS recommended_alternatives JSON",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS is_premium BOOLEAN DEFAULT FALSE",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS subscription_tier VARCHAR DEFAULT 'free'",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS subscription_expires_at TIMESTAMP",
        "ALTER TABLE \"user\" ADD COLUMN IF NOT EXISTS country VARCHAR DEFAULT 'EG'",
    ]
    if IS_SQLITE:
        statements = [
            "ALTER TABLE skinprofile ADD COLUMN age_range VARCHAR DEFAULT ''",
            "ALTER TABLE scanhistory ADD COLUMN recommended_alternatives JSON",
            "ALTER TABLE user ADD COLUMN is_premium BOOLEAN DEFAULT 0",
            "ALTER TABLE user ADD COLUMN subscription_tier VARCHAR DEFAULT 'free'",
            "ALTER TABLE user ADD COLUMN subscription_expires_at DATETIME",
            "ALTER TABLE user ADD COLUMN country VARCHAR DEFAULT 'EG'",
        ]

    with engine.begin() as conn:
        for sql in statements:
            try:
                conn.execute(text(sql))
            except Exception:
                pass


def get_session() -> Generator[Session, None, None]:
    """FastAPI dependency — yields a DB session and closes it after the request."""
    with Session(engine) as session:
        yield session
