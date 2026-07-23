"""Veritabanı motoru (engine) ve oturum (session) yönetimi."""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

engine = create_engine(
    settings.SQLALCHEMY_DATABASE_URI,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 10},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: her istek (request) için bir DB oturumu sağlar ve
    işlem bitince otomatik olarak kapatır."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
