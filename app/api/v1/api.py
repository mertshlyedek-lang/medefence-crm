"""API v1 alt router'larının toplandığı ana router.

Yeni bir kaynak (resource) eklendiğinde (örn. `users`, `production_lots`),
ilgili endpoint modülü burada `include_router` ile bağlanmalıdır.
"""
from fastapi import APIRouter

from app.api.v1 import dashboard, excel, lots, ocr, pallets
from app.api.v1.endpoints import auth, health

api_router = APIRouter()

api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(lots.router, prefix="/lots", tags=["lots"])
api_router.include_router(ocr.router, prefix="/ocr", tags=["ocr"])
api_router.include_router(excel.router, prefix="/excel", tags=["excel"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(pallets.router, prefix="/pallets", tags=["pallets"])
