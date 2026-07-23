"""Veritabanı motoru (engine) ve oturum (session) yönetimi."""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

_DATABASE_URL = settings.SQLALCHEMY_DATABASE_URI

# PostgreSQL ve SQLite farklı `connect_args` bekler; DB geçici olarak
# erişilemez olduğunda uygulamanın süresiz asılı kalmaması için PostgreSQL'e
# bağlantı zaman aşımı eklenir. SQLite dosya tabanlı veritabanı ise
# (fallback modu), FastAPI'nin çoklu thread'li ortamında güvenli kullanım
# için `check_same_thread=False` gerekir.
if _DATABASE_URL.startswith("sqlite"):
    _connect_args: dict = {"check_same_thread": False}
else:
    _connect_args = {"connect_timeout": 10}

engine = create_engine(
    _DATABASE_URL,
    pool_pre_ping=True,
    connect_args=_connect_args,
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
