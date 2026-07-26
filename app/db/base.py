"""Alembic ve DB oluşturma (create_all) işlemlerinin, tüm modellerin
metadata'sını görebilmesi için tek bir import noktası.

Alembic `env.py` içinde sadece bu modül import edilir; yeni bir model
eklendiğinde onu `app/models/__init__.py` içine eklemeniz yeterlidir.
"""
from app.db.base_class import Base  # noqa: F401
from app.models import (  # noqa: F401
    ExcelLog,
    LotSequence,
    PalletBoxScan,
    PalletLotAllocation,
    PalletWorkOrder,
    ProductionLot,
    User,
)
