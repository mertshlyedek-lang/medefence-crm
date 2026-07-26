"""Uygulama başlangıcındaki (lifespan) veritabanı yeniden deneme (retry)
mantığı için testler.

Arka plan: Render (ve benzeri PaaS'lar) yeni oluşturulan bir veritabanını
web servisiyle neredeyse aynı anda ayağa kaldırabilir; bu durumda uygulama,
veritabanı henüz bağlantı kabul etmeye hazır olmadan önce başlayıp tek
seferlik bir bağlantı hatasıyla admin oluşturmayı hiç deneyemeden vazgeçmiş
olabiliyordu. Bu testler, geçici (transient) hataların artık kalıcı bir
"admin hiç oluşmadı" durumuna yol açmadığını doğrular.
"""
import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.user import User


@pytest.fixture()
def flaky_db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = session_local()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture(autouse=True)
def _clear_overrides_after_test():
    yield
    app.dependency_overrides.clear()


def test_lifespan_retries_and_recovers_from_transient_db_failure(flaky_db_session, monkeypatch):
    """İlk 2 deneme (örn. Render'da veritabanının henüz hazır olmaması)
    başarısız olsa bile, veritabanı erişilebilir hale gelince (3. deneme)
    admin başarıyla oluşturulmalı — tek seferlik bir hata kalıcı olmamalı."""
    sleep_calls: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleep_calls.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    attempt_counter = {"count": 0}

    def _flaky_override_get_db():
        attempt_counter["count"] += 1
        if attempt_counter["count"] <= 2:
            raise RuntimeError("Simüle edilmiş geçici veritabanı bağlantı hatası")
        yield flaky_db_session

    app.dependency_overrides[get_db] = _flaky_override_get_db

    with TestClient(app):
        pass

    assert attempt_counter["count"] == 3
    assert sleep_calls == [1, 2]  # ilk 2 başarısız denemeden sonra üstel bekleme yapıldı

    admin = flaky_db_session.execute(
        select(User).where(User.email == settings.DEFAULT_ADMIN_EMAIL)
    ).scalar_one_or_none()
    assert admin is not None


def test_lifespan_does_not_crash_app_after_exhausting_all_retries(monkeypatch):
    """5 denemenin tamamı başarısız olsa bile FastAPI uygulaması çökmemeli;
    (veritabanı gerektirmeyen) kök endpoint çalışmaya devam etmeli. (Not:
    `/api/v1/health` DB'ye bağımlı olduğu için burada kasıtlı kullanılmadı —
    bu test veritabanı tamamen erişilemezken bile sunucunun ayakta
    kaldığını, yalnızca DB'ye bağımlı isteklerin hata verdiğini doğrular.)"""

    async def fake_sleep(seconds: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    def _always_failing_get_db():
        raise RuntimeError("Veritabanına hiçbir zaman bağlanılamıyor")
        yield  # pragma: no cover - asla ulaşılmaz; generator sözdizimi için gerekli

    app.dependency_overrides[get_db] = _always_failing_get_db

    with TestClient(app) as client:
        response = client.get("/", follow_redirects=False)
        assert response.status_code < 500
