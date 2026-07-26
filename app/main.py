"""FastAPI uygulama giriş noktası (entry point)."""
import asyncio
import hashlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.api import api_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.services.user_service import seed_default_admin

logger = logging.getLogger(__name__)

# Render (ve benzeri PaaS'lar) yeni oluşturulan bir veritabanını web
# servisiyle yaklaşık aynı anda ayağa kaldırabilir; bu durumda uygulama,
# veritabanı henüz bağlantı kabul etmeye hazır olmadan önce başlayabilir.
# Bu yüzden başlangıç DB işlemleri (tablo oluşturma + admin seed), üstel
# bekleme (exponential backoff) ile birkaç kez denenir; tek seferlik bir
# bağlantı hatası artık kalıcı olarak "admin hiç oluşmadı" durumuna yol
# açmaz.
_STARTUP_DB_MAX_ATTEMPTS = 5
_STARTUP_DB_RETRY_DELAYS_SECONDS = (1, 2, 4, 8)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Uygulama başlangıcında (startup):

    1. `Base.metadata.create_all(...)` ile eksik olan tüm
       veritabanı tabloları otomatik oluşturulur (idempotenttir; zaten var
       olan tabloları/tipleri tekrar oluşturmaya çalışmaz). Bu, Alembic
       migrasyonlarının ayrıca çalıştırılmadığı ortamlarda (örn. Render'da
       `alembic upgrade head` build adımına eklenmemişse) uygulamanın
       "relation does not exist" hatasıyla çökmesini önler.
    2. Veritabanında hiç kullanıcı yoksa (örn. Render'da yeni oluşturulan
       bir veritabanı) giriş yapılabilmesi için varsayılan bir Admin
       kullanıcısı (`DEFAULT_ADMIN_EMAIL` / `DEFAULT_ADMIN_PASSWORD`)
       otomatik (auto-seed) oluşturulur.

    Her iki adım da `get_db` bağımlılığı üzerinden (varsa test/override
    session'ı da dahil olmak üzere) alınan bir oturumla çalışır, böylece
    testlerde gerçek PostgreSQL'e bağlanmaya çalışılmaz; `create_all` de
    aynı oturumun bağlı olduğu engine üzerinden (`db.get_bind()`) çalıştırılır.

    Veritabanı henüz hazır değilse (örn. yeni oluşturulan bir Render
    Postgres'i ilk saniyelerde bağlantı kabul etmiyorsa), işlem üstel
    bekleme ile en fazla `_STARTUP_DB_MAX_ATTEMPTS` kez tekrar denenir.
    """
    db_dependency = app.dependency_overrides.get(get_db, get_db)

    for attempt in range(1, _STARTUP_DB_MAX_ATTEMPTS + 1):
        db_generator = db_dependency()
        try:
            db = next(db_generator)
            Base.metadata.create_all(bind=db.get_bind())
            seed_default_admin(db)
            break  # başarılı: retry döngüsünden çık
        except Exception as exc:  # pragma: no cover - beklenmedik DB hatalarında uygulamayı düşürme
            is_last_attempt = attempt == _STARTUP_DB_MAX_ATTEMPTS
            if is_last_attempt:
                logger.exception(
                    "Veritabanı başlangıç işlemleri (tablo oluşturma / admin seed) "
                    "%d denemenin tümünde başarısız oldu; uygulama yine de başlatılıyor "
                    "(giriş/API istekleri veritabanı erişilebilir olana kadar hata verebilir).",
                    _STARTUP_DB_MAX_ATTEMPTS,
                )
            else:
                delay = _STARTUP_DB_RETRY_DELAYS_SECONDS[attempt - 1]
                logger.warning(
                    "Veritabanı başlangıç işlemleri başarısız (deneme %d/%d): %s. "
                    "%d saniye sonra tekrar denenecek.",
                    attempt,
                    _STARTUP_DB_MAX_ATTEMPTS,
                    exc,
                    delay,
                )
                await asyncio.sleep(delay)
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
_DASHBOARD_ASSET_FILES = ("app.js", "styles.css")


def _compute_dashboard_asset_version() -> str:
    """`app.js`/`styles.css` içeriğinin özetinden (hash) bir sürüm dizesi
    üretir. Statik dosyalar tarayıcı/CDN tarafından agresif biçimde
    önbelleğe alınabildiğinden (özellikle açık bir `Cache-Control` başlığı
    yokken oluşan sezgisel önbellekleme), her deploy'da içerik değiştiğinde
    bu sürüm de otomatik olarak değişir; `index.html` içindeki
    `<script src>`/`<link href>` bu sürümle etiketlenerek tarayıcının eski
    (stale) bir JS/CSS dosyasını göstermeye devam etmesi engellenir.
    """
    hasher = hashlib.sha256()
    for file_name in _DASHBOARD_ASSET_FILES:
        file_path = _STATIC_DASHBOARD_DIR / file_name
        if file_path.exists():
            hasher.update(file_path.read_bytes())
    return hasher.hexdigest()[:10]


if _STATIC_DASHBOARD_DIR.exists():
    _DASHBOARD_ASSET_VERSION = _compute_dashboard_asset_version()

    def _render_dashboard_index() -> str:
        html = (_STATIC_DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")
        for file_name in _DASHBOARD_ASSET_FILES:
            html = html.replace(
                f'"/dashboard/{file_name}"',
                f'"/dashboard/{file_name}?v={_DASHBOARD_ASSET_VERSION}"',
            )
        return html

    # `index.html`'i, cache-busting sürüm parametresi eklenmiş şekilde
    # dinamik olarak döndüren bu route'lar, aşağıdaki StaticFiles mount'undan
    # ÖNCE tanımlanmalıdır (Starlette route'ları kayıt sırasına göre eşler;
    # mount önce tanımlanırsa bu daha spesifik path'leri gölgeler).
    @app.get("/dashboard/", include_in_schema=False)
    @app.get("/dashboard/index.html", include_in_schema=False)
    def dashboard_index() -> HTMLResponse:
        return HTMLResponse(
            content=_render_dashboard_index(),
            headers={"Cache-Control": "no-cache"},
        )

    app.mount(
        "/dashboard",
        StaticFiles(directory=_STATIC_DASHBOARD_DIR, html=True),
        name="dashboard",
    )


@app.get("/", tags=["root"], summary="Kök endpoint")
def root() -> RedirectResponse:
    return RedirectResponse(url="/dashboard/")
