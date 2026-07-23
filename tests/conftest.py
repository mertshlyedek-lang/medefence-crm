"""Pytest fixture'ları: her test için izole, SQLite in-memory bir veritabanı
ve bu veritabanına bağlı bir FastAPI `TestClient` sağlar.

Not: Üretimde PostgreSQL kullanılır. `lot_service` içindeki
`SELECT ... FOR UPDATE` satır kilidi PostgreSQL'e özgü gerçek eşzamanlılık
garantisi sağlar; SQLite bunu (sessizce yok sayarak) desteklemez. Bu yüzden
testler iş mantığının (lot numarası formatı, sıra artışı, filtreleme, rol
yetkilendirmesi) doğruluğunu tek-thread senaryolarında doğrular. Gerçek
eşzamanlılık garantisi, üretime almadan önce PostgreSQL üzerinde ayrıca
yük testi ile doğrulanmalıdır.
"""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.security import create_access_token, get_password_hash  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User, UserRole  # noqa: E402


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    session = testing_session_local()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def make_user(
    db_session,
    *,
    username: str,
    role: UserRole,
    password: str = "Test1234!",
    is_active: bool = True,
) -> User:
    """Test veritabanında doğrudan (hashlenmiş şifreyle) bir kullanıcı oluşturur."""
    user = User(
        full_name=f"{username.title()} Test",
        username=username,
        email=f"{username}@example.com",
        hashed_password=get_password_hash(password),
        role=role,
        is_active=is_active,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def auth_headers(user: User) -> dict:
    """Verilen kullanıcı için geçerli bir JWT üretip Authorization header'ı döner."""
    token = create_access_token(subject=str(user.id), role=user.role.value)
    return {"Authorization": f"Bearer {token}"}
