from typing import Generator

from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings


# Consistent naming to avoid Alembic diff churn
convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=convention)
Base = declarative_base(metadata=metadata)


def get_engine():
    if not settings.DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured")
    return create_engine(settings.DATABASE_URL, pool_pre_ping=True, future=True)


# DB 연결 시도 (실패해도 계속 진행)
try:
    engine = get_engine() if settings.DATABASE_URL else None
except Exception as e:
    print(f"Warning: Database connection failed: {e}. Continuing without database.")
    engine = None

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False, future=True) if engine else None


def get_db() -> Generator:
    if engine is None or SessionLocal is None:
        # DB가 없으면 None을 yield하고 종료
        yield None
        return
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

