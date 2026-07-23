"""FastAPI uygulama giriş noktası (entry point)."""
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.api import api_router
from app.core.config import settings
from app.db.session import get_db
from app.services.user_service import seed_default_admin

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Uygulama başlangıcında (startup) veritabanında hiç kullanıcı yoksa
    (örn. Render'da sıfırdan oluşturulan bir veritabanı) giriş yapılabilmesi
    için varsayılan bir Admin kullanıcısını otomatik (auto-seed) oluşturur.

    `get_db` bağımlılığı üzerinden (varsa test/override session'ı da dahil
    olmak üzere) bir oturum alınır, böylece testlerde gerçek PostgreSQL'e
    bağlanmaya çalışılmaz.
    """
    db_dependency = app.dependency_overrides.get(get_db, get_db)
    db_generator = db_dependency()
    db = next(db_generator)
    try:
        seed_default_admin(db)
    except Exception:  # pragma: no cover - beklenmedik DB hatalarında uygulamayı düşürme
        logger.exception("Varsayılan admin kullanıcısı oluşturulurken hata oluştu.")
    finally:
        db_generator.close()
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
    lifespan=lifespan,
)

if settings.BACKEND_CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(api_router, prefix=settings.API_V1_STR)

# Yönetici Admin Dashboard'u (statik HTML/JS/CSS, Tailwind CDN tabanlı).
_STATIC_DASHBOARD_DIR = Path(__file__).resolve().parent / "static" / "dashboard"
if _STATIC_DASHBOARD_DIR.exists():
    app.mount(
        "/dashboard",
        StaticFiles(directory=_STATIC_DASHBOARD_DIR, html=True),
        name="dashboard",
    )


@app.get("/", tags=["root"], summary="Kök endpoint")
def root() -> RedirectResponse:
    return RedirectResponse(url="/dashboard/")
