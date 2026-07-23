"""JWT tabanlı giriş (login) akışı ve yetkilendirme testleri."""
from app.models.user import UserRole
from tests.conftest import make_user


def test_login_success_returns_jwt_token(client, db_session):
    make_user(db_session, username="merkez_user", role=UserRole.MERKEZ, password="Sifre123!")

    response = client.post(
        "/api/v1/auth/login",
        data={"username": "merkez_user", "password": "Sifre123!"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 0


def test_login_wrong_password_returns_401(client, db_session):
    make_user(db_session, username="depo_user", role=UserRole.DEPO, password="Sifre123!")

    response = client.post(
        "/api/v1/auth/login",
        data={"username": "depo_user", "password": "yanlis-sifre"},
    )

    assert response.status_code == 401


def test_login_unknown_user_returns_401(client):
    response = client.post(
        "/api/v1/auth/login",
        data={"username": "olmayan_kullanici", "password": "hersey"},
    )

    assert response.status_code == 401


def test_login_inactive_user_returns_403(client, db_session):
    make_user(
        db_session,
        username="pasif_user",
        role=UserRole.FABRIKA,
        password="Sifre123!",
        is_active=False,
    )

    response = client.post(
        "/api/v1/auth/login",
        data={"username": "pasif_user", "password": "Sifre123!"},
    )

    assert response.status_code == 403


def test_protected_endpoint_requires_token(client):
    response = client.get("/api/v1/lots/")
    assert response.status_code == 401


def test_protected_endpoint_rejects_invalid_token(client):
    response = client.get(
        "/api/v1/lots/", headers={"Authorization": "Bearer gecersiz.token.degeri"}
    )
    assert response.status_code == 401
