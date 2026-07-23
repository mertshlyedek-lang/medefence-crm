"""PostgreSQL native ENUM tipleri için ortak yardımcı.

SQLAlchemy'nin `Enum` tipi, Python `enum.Enum` sınıfı verildiğinde varsayılan
olarak üyenin `.name` özelliğini (örn. "ADMIN") veritabanına yazar. Ancak bu
projedeki Alembic migrasyonları, veritabanı seviyesindeki native ENUM
tiplerini üyelerin `.value` değerleriyle (örn. "admin") oluşturur (bkz.
`alembic/versions/53314440fc93_*`). Bu tutarsızlık, gerçek PostgreSQL'e karşı
`INSERT`/`UPDATE` yapılırken
`psycopg2.errors.InvalidTextRepresentation: invalid input value for enum ...`
hatasına yol açar (SQLite testlerinde CHECK constraint da isimle üretildiği
için bu hata testlerde yakalanamaz).

`PgEnum`, `values_callable` parametresiyle SQLAlchemy'ye üyenin `.value`
değerini kullanmasını söyleyerek modeli veritabanıyla uyumlu hale getirir.
"""
from __future__ import annotations

import enum
from typing import TypeVar

from sqlalchemy import Enum

_E = TypeVar("_E", bound=enum.Enum)


def PgEnum(enum_cls: type[_E], *, name: str) -> Enum:
    """Verilen Python Enum sınıfı için, `.value` bazlı native PostgreSQL
    ENUM tipine karşılık gelen bir SQLAlchemy `Enum` tipi döndürür."""
    return Enum(
        enum_cls,
        name=name,
        native_enum=True,
        values_callable=lambda obj: [e.value for e in obj],
    )
