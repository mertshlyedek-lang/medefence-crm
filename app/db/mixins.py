"""Modeller arasında tekrar eden ortak kolonlar için mixin sınıfları."""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column


class UUIDPrimaryKeyMixin:
    """Tüm tablolar için UUID tipinde birincil anahtar (primary key) sağlar.

    Entegre (Merkez / Fabrika / Depo) çoklu-lokasyon senaryolarında, kayıtların
    farklı ortamlarda çakışmadan (collision) üretilebilmesi için sıralı Integer
    yerine UUID tercih edilmiştir.
    """

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True
    )


class TimestampMixin:
    """Kayıt oluşturma / güncelleme zaman damgalarını otomatik yönetir."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
