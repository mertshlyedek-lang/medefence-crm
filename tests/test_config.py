"""`Settings.SQLALCHEMY_DATABASE_URI` bağlantı dizesi çözümleme mantığı için
testler (Render'da yaşanan "giriş yapılamıyor" / SQLAlchemy dialect hatasının
kök nedeni olan `DATABASE_URL` şema ve fallback davranışı).

`_env_file=None` verilerek gerçek `.env` dosyasının bu testleri etkilememesi
sağlanır; her senaryo yalnızca açıkça verilen değerlere göre değerlendirilir.
"""
from app.core.config import Settings


def test_database_url_with_legacy_postgres_scheme_is_fixed():
    """Render/Heroku tarzı eski `postgres://` şeması, SQLAlchemy/psycopg2 ile
    uyumlu `postgresql://` şemasına otomatik çevrilmelidir."""
    settings = Settings(
        _env_file=None,
        DATABASE_URL="postgres://user:pass@dbhost:5432/mydb",
        POSTGRES_SERVER="",
    )

    uri = settings.SQLALCHEMY_DATABASE_URI

    assert uri == "postgresql://user:pass@dbhost:5432/mydb"
    assert not uri.startswith("postgres://")


def test_database_url_with_modern_scheme_is_untouched():
    settings = Settings(
        _env_file=None,
        DATABASE_URL="postgresql://user:pass@dbhost:5432/mydb",
        POSTGRES_SERVER="",
    )

    assert settings.SQLALCHEMY_DATABASE_URI == "postgresql://user:pass@dbhost:5432/mydb"


def test_falls_back_to_sqlite_when_nothing_configured():
    """Ne `DATABASE_URL` ne de `POSTGRES_SERVER` ayarlanmışsa (örn. Render'da
    veritabanı bağlanmamış), uygulama çökmemek için SQLite'a düşmelidir."""
    settings = Settings(_env_file=None, DATABASE_URL=None, POSTGRES_SERVER="")

    uri = settings.SQLALCHEMY_DATABASE_URI

    assert uri.startswith("sqlite:///")
    assert uri == settings.SQLITE_FALLBACK_URL


def test_uses_postgres_components_when_server_set_and_no_database_url():
    """Yerel geliştirme/docker-compose senaryosu: `DATABASE_URL` yok ama
    `POSTGRES_SERVER` açıkça ayarlanmış; parçalardan bağlantı kurulmalı."""
    settings = Settings(
        _env_file=None,
        DATABASE_URL=None,
        POSTGRES_SERVER="dbhost",
        POSTGRES_PORT=5432,
        POSTGRES_USER="medefence",
        POSTGRES_PASSWORD="secret",
        POSTGRES_DB="medefence_crm",
    )

    uri = settings.SQLALCHEMY_DATABASE_URI

    assert uri.startswith("postgresql+psycopg2://")
    assert "dbhost" in uri
    assert "medefence_crm" in uri


def test_database_url_takes_priority_over_postgres_components():
    """Her ikisi de ayarlanmışsa `DATABASE_URL` öncelikli olmalıdır."""
    settings = Settings(
        _env_file=None,
        DATABASE_URL="postgresql://envuser:envpass@renderhost:5432/renderdb",
        POSTGRES_SERVER="ignored-local-host",
    )

    uri = settings.SQLALCHEMY_DATABASE_URI

    assert "renderhost" in uri
    assert "ignored-local-host" not in uri
