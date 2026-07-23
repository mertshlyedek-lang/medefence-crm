"""Lot numarası üretiminde kullanılan atomik sayaç (sequence) tablosu.

Her (üretim tarihi, makine kodu, vardiya) anahtar kombinasyonu için o günkü
son kullanılan sıra numarasını (günlük revizyon no) tutar.
`app.services.lot_service` bu satırı `SELECT ... FOR UPDATE` ile kilitleyip
artırarak, eşzamanlı (concurrent) lot üretim isteklerinde çakışma
(collision) oluşmasını veritabanı seviyesinde engeller.
"""
from datetime import date

from sqlalchemy import Date, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base
from app.db.enum_types import PgEnum
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.production_lot import ShiftEnum


class LotSequence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """(üretim_tarihi, makine_kodu, vardiya) başına son günlük sıra
    (revizyon) numarasını tutan sayaç."""

    __tablename__ = "lot_sequences"
    __table_args__ = (
        UniqueConstraint(
            "production_date", "machine_code", "shift", name="uq_lot_sequences_key"
        ),
    )

    production_date: Mapped[date] = mapped_column(Date, nullable=False)
    machine_code: Mapped[str] = mapped_column(String(20), nullable=False)
    shift: Mapped[ShiftEnum] = mapped_column(
        PgEnum(ShiftEnum, name="shift_enum"), nullable=False
    )
    last_value: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    def __repr__(self) -> str:
        return (
            f"<LotSequence {self.production_date}-{self.machine_code}-"
            f"{self.shift}={self.last_value}>"
        )
