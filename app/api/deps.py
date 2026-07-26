"""Kimlik doğrulama (authentication) ve rol tabanlı yetkilendirme
(authorization) için ortak FastAPI dependency'leri.

Kullanım örneği:

    @router.post(
        "/generate",
        dependencies=[Depends(require_lot_operator)],
    )
    def generate_lot(...): ...

veya kullanıcı nesnesine ihtiyaç varsa:

    def generate_lot(current_user: User = Depends(require_lot_operator)): ...
"""
import uuid
from typing import Iterable

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User, UserRole

# `tokenUrl`, Swagger UI'daki "Authorize" butonunun token almak için
# çağıracağı endpoint'i belirtir.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_STR}/auth/login")

_CREDENTIALS_EXCEPTION = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Kimlik bilgileri doğrulanamadı",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    """JWT'yi çözer ve ilişkili kullanıcıyı veritabanından getirir."""
    try:
        payload = decode_access_token(token)
        subject = payload.get("sub")
        if subject is None:
            raise _CREDENTIALS_EXCEPTION
        user_id = uuid.UUID(subject)
    except (JWTError, ValueError):
        raise _CREDENTIALS_EXCEPTION from None

    user = db.get(User, user_id)
    if user is None:
        raise _CREDENTIALS_EXCEPTION
    return user


def get_current_active_user(current_user: User = Depends(get_current_user)) -> User:
    """Kullanıcının hesabının aktif olduğunu doğrular."""
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Kullanıcı hesabı pasif durumda",
        )
    return current_user


class RoleChecker:
    """Kullanıcının izin verilen rollerden birine sahip olmasını zorunlu kılan
    dependency. Farklı endpoint'ler için farklı rol setleriyle örneklenebilir.
    """

    def __init__(self, allowed_roles: Iterable[UserRole]) -> None:
        self.allowed_roles = set(allowed_roles)

    def __call__(
        self, current_user: User = Depends(get_current_active_user)
    ) -> User:
        if current_user.role not in self.allowed_roles:
            allowed = ", ".join(role.value for role in self.allowed_roles)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Bu işlem için yetkiniz yok. "
                    f"Gerekli rol(ler): {allowed}"
                ),
            )
        return current_user


# Sık kullanılan rol kombinasyonları için hazır dependency'ler.
require_admin = RoleChecker([UserRole.ADMIN])
require_merkez_or_admin = RoleChecker([UserRole.ADMIN, UserRole.MERKEZ])
require_lot_operator = RoleChecker(
    [UserRole.ADMIN, UserRole.MERKEZ, UserRole.FABRIKA]
)
# Paletleme modülü: Palet İş Emri (reçete) tanımlamak yalnızca Kalite
# Kontrol yetkisine (Admin/Merkez) açıktır — bkz. require_merkez_or_admin.
# Saha çalışanının koli okutması ise üretim/depo/yönetim rollerinin tümüne
# açıktır (fiziksel dizim işini kimin yaptığı fabrikadan fabrikaya değişebilir).
require_pallet_operator = RoleChecker(
    [UserRole.ADMIN, UserRole.MERKEZ, UserRole.FABRIKA, UserRole.DEPO]
)
