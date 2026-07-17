from typing import Generator

from sqlmodel import Session, SQLModel, create_engine

from models import MenstrualCycle, Product, ScanHistory, SkinProfile, User

DATABASE_URL = "sqlite:///nadara.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)


def create_db_and_tables() -> None:
    """تنشئ ملف nadara.db وجميع الجداول المعرّفة في models.py."""
    SQLModel.metadata.create_all(engine)


def get_session() -> Generator[Session, None, None]:
    """Dependency لـ FastAPI — تولّد جلسة DB وتغلقها بعد انتهاء الطلب."""
    with Session(engine) as session:
        yield session
