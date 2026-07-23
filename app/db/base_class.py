"""SQLAlchemy declarative taban sınıfı."""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Tüm ORM modelleri bu sınıftan türetilmelidir."""

    pass
