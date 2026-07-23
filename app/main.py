"""FastAPI uygulama giriş noktası (entry point)."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.api import api_router
from app.core.config import settings

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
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
