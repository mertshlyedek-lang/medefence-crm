"""Uygulama başlangıcında (startup) otomatik oluşturulan varsayılan Admin
kullanıcısı (auto-seed) için testler.

Amaç: Render gibi ortamlarda veritabanı sıfırdan oluşturulduğunda, hiç
kullanıcı yokken sisteme giriş yapılamaması sorununu önlemek.
"""
from sqlalchemy import select

from app.core.config import settings
from app.models.user import User, UserRole
from app.services.user_service import get_user_by_email, seed_default_admin


def test_lifespan_seeds_default_admin_when_db_empty(client, db_session):
    """`client` fixture'ı oluşturulurken (TestClient context'e girerken)
    lifespan tetiklenir ve boş veritabanına varsayılan admin eklenmelidir."""
    user = get_user_by_email(db_session, settings.DEFAULT_ADMIN_EMAIL)

    assert user is not None
    assert user.username == settings.DEFAULT_ADMIN_USERNAME
    assert user.role == UserRole.ADMIN
    assert user.is_active is True


def test_default_admin_can_login(client, db_session):
    """Otomatik oluşturulan varsayılan admin, kendi kullanıcı adı/şifresiyle
    giriş yapıp JWT alabilmelidir."""
    response = client.post(
        "/api/v1/auth/login",
        data={
            "username": settings.DEFAULT_ADMIN_USERNAME,
            "password": settings.DEFAULT_ADMIN_PASSWORD,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"


def test_seed_default_admin_is_idempotent(db_session):
    """Fonksiyon birden çok kez çağrılsa bile tekrar kullanıcı oluşturmamalı
    (Render'da uygulama her yeniden başladığında çağrılacağı için kritik)."""
    seed_default_admin(db_session)
    seed_default_admin(db_session)
    seed_default_admin(db_session)

    matching_users = db_session.execute(
        select(User).where(User.email == settings.DEFAULT_ADMIN_EMAIL)
    ).scalars().all()

    assert len(matching_users) == 1


def test_seed_default_admin_skips_if_user_already_exists(db_session):
    """Aynı e-posta/kullanıcı adına sahip bir kullanıcı zaten varsa (örn.
    admin şifresini elle değiştirmiş bir yönetici), seed fonksiyonu onu
    ezip sıfırlamamalıdır."""
    from app.core.security import get_password_hash

    custom_admin = User(
        full_name="Elle Oluşturulan Admin",
        username=settings.DEFAULT_ADMIN_USERNAME,
        email=settings.DEFAULT_ADMIN_EMAIL,
        hashed_password=get_password_hash("BaskaBirSifre!23"),
        role=UserRole.ADMIN,
    )
    db_session.add(custom_admin)
    db_session.commit()

    seed_default_admin(db_session)

    matching_users = db_session.execute(
        select(User).where(User.email == settings.DEFAULT_ADMIN_EMAIL)
    ).scalars().all()
    assert len(matching_users) == 1
    assert matching_users[0].hashed_password == custom_admin.hashed_password
