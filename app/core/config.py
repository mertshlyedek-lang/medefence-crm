"""
Uygulama genelinde kullanılan ayarlar (settings).

Değerler önce ortam değişkenlerinden, bulunamazsa proje kök dizinindeki
`.env` dosyasından okunur. Bkz. `.env.example`.
"""
import logging
from functools import lru_cache
from typing import List

from pydantic import PostgresDsn, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Genel
    PROJECT_NAME: str = "Medefence CRM & MES"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # Güvenlik
    SECRET_KEY: str = "CHANGE_ME_TO_A_RANDOM_SECRET_KEY"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # PostgreSQL
    # `DATABASE_URL`: Render (ve Heroku benzeri PaaS'lar) tarafından yönetilen
    # Postgres eklentisi bağlıysa otomatik olarak enjekte edilen tam bağlantı
    # dizesi (örn. "postgres://user:pass@host:5432/db"). Ayarlanmışsa
    # `POSTGRES_*` alanlarının önüne geçer; bkz. `SQLALCHEMY_DATABASE_URI`.
    DATABASE_URL: str | None = None
    # Aşağıdaki `POSTGRES_*` alanları, `DATABASE_URL` ayarlanmadığında ve
    # parça parça bir bağlantı kurulmak istendiğinde (örn. yerel geliştirme,
    # docker-compose) kullanılır. `POSTGRES_SERVER` boş bırakılırsa (varsayılan)
    # ve `DATABASE_URL` de yoksa, uygulama çökmemek için otomatik olarak yerel
    # bir SQLite veritabanına düşer.
    POSTGRES_SERVER: str = ""
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "medefence"
    POSTGRES_PASSWORD: str = "changeme"
    POSTGRES_DB: str = "medefence_crm"

    # `DATABASE_URL`/`POSTGRES_*` hiçbiri ayarlanmadığında kullanılacak
    # yerel SQLite dosya yolu (bağlantı dizesi olarak).
    SQLITE_FALLBACK_URL: str = "sqlite:///./sql_app.db"

    # CORS
    BACKEND_CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:5173"]

    # AI destekli evrak okuma (OCR)
    OCR_PROVIDER: str = "openai"  # "openai" (GPT-4o Vision) | "gemini"
    OCR_MODEL: str | None = None  # boş bırakılırsa sağlayıcının varsayılan modeli kullanılır
    OPENAI_API_KEY: str | None = None
    GEMINI_API_KEY: str | None = None
    MAX_UPLOAD_SIZE_MB: int = 15

    # Uygulama ilk (boş veritabanıyla) başladığında otomatik oluşturulan
    # varsayılan Admin kullanıcısı (örn. Render'da ilk deploy sonrası giriş yapabilmek için).
    DEFAULT_ADMIN_USERNAME: str = "admin"
    DEFAULT_ADMIN_EMAIL: str = "admin@medefence.com"
    DEFAULT_ADMIN_PASSWORD: str = "admin123"
    DEFAULT_ADMIN_FULL_NAME: str = "Sistem Yöneticisi"

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: str | List[str]) -> List[str] | str:
        if isinstance(v, str) and not v.startswith("["):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    @property
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        """Etkin SQLAlchemy bağlantı dizesini, aşağıdaki öncelik sırasına
        göre üretir; hiçbir DB ayarlanmamışsa uygulama çökmesin diye SQLite'a
        güvenli bir şekilde düşer:

        1. `DATABASE_URL` ayarlıysa (Render vb.) onu kullanır. Eski
           `postgres://` şeması, SQLAlchemy 1.4+/psycopg2 ile uyumlu olan
           `postgresql://` şemasına otomatik çevrilir.
        2. `DATABASE_URL` yoksa ama `POSTGRES_SERVER` açıkça ayarlanmışsa
           (yerel geliştirme / docker-compose), `POSTGRES_*` parçalarından
           bir bağlantı dizesi kurar.
        3. Hiçbiri ayarlanmamışsa `SQLITE_FALLBACK_URL`'e düşer.
        """
        if self.DATABASE_URL:
            url = self.DATABASE_URL
            if url.startswith("postgres://"):
                url = url.replace("postgres://", "postgresql://", 1)
                logger.warning(
                    "DATABASE_URL 'postgres://' şemasıyla ayarlanmış; "
                    "SQLAlchemy uyumluluğu için 'postgresql://' olarak düzeltildi."
                )
            return url

        if self.POSTGRES_SERVER:
            return str(
                PostgresDsn.build(
                    scheme="postgresql+psycopg2",
                    username=self.POSTGRES_USER,
                    password=self.POSTGRES_PASSWORD,
                    host=self.POSTGRES_SERVER,
                    port=self.POSTGRES_PORT,
                    path=self.POSTGRES_DB,
                )
            )

        logger.warning(
            "Ne DATABASE_URL ne de POSTGRES_SERVER ayarlanmış; uygulama "
            "çökmemesi için yerel SQLite veritabanına (%s) düşülüyor. "
            "Üretimde bu genellikle yanlış bir yapılandırmaya işaret eder.",
            self.SQLITE_FALLBACK_URL,
        )
        return self.SQLITE_FALLBACK_URL


@lru_cache
def get_settings() -> Settings:
    """Settings nesnesini önbelleğe alarak tekil (singleton) şekilde döndürür."""
    return Settings()


settings = get_settings()
