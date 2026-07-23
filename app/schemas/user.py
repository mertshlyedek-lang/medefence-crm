"""Kullanıcı (User) ile ilgili Pydantic şemaları."""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.user import UserRole


class UserBase(BaseModel):
    full_name: str = Field(..., max_length=150)
    username: str = Field(..., max_length=50)
    email: EmailStr | None = None
    role: UserRole = UserRole.FABRIKA


class UserCreate(UserBase):
    """Yeni kullanıcı oluştururken (yalnızca Admin) kullanılan giriş şeması."""

    password: str = Field(..., min_length=8, max_length=128)


class UserRead(UserBase):
    """API yanıtlarında dönen, hassas alanları (şifre) içermeyen kullanıcı şeması."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    is_active: bool
    created_at: datetime
