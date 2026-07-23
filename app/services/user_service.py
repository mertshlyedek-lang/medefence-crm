"""Kullanıcı yönetimi ve kimlik doğrulama ile ilgili iş mantığı."""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_password_hash, verify_password
from app.models.user import User, UserRole
from app.schemas.user import UserCreate

logger = logging.getLogger(__name__)


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.execute(
        select(User).where(User.username == username)
    ).scalar_one_or_none()


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.execute(select(User).where(User.email == email)).scalar_one_or_none()


def create_user(db: Session, user_in: UserCreate) -> User:
    """Şifreyi hashleyerek yeni bir kullanıcı oluşturur."""
    user = User(
        full_name=user_in.full_name,
        username=user_in.username,
        email=user_in.email,
        hashed_password=get_password_hash(user_in.password),
        role=user_in.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, *, username: str, password: str) -> User | None:
    """Kullanıcı adı/şifre doğrularsa `User` nesnesini, aksi halde `None` döner."""
    user = get_user_by_username(db, username)
    if user is None or not verify_password(password, user.hashed_password):
        return None
    return user


def seed_default_admin(db: Session) -> User | None:
    """Veritabanında hiç kullanıcı yoksa (örn. Render'da ilk deploy) sisteme
    giriş yapılabilmesi için varsayılan bir Admin kullanıcısı oluşturur.

    Uygulama her başlangıçta (startup) çağrılır; `DEFAULT_ADMIN_EMAIL`
    e-postasına veya `DEFAULT_ADMIN_USERNAME` kullanıcı adına sahip bir
    kullanıcı zaten varsa hiçbir şey yapmadan geri döner (idempotent).
    """
    existing = get_user_by_email(db, settings.DEFAULT_ADMIN_EMAIL) or get_user_by_username(
        db, settings.DEFAULT_ADMIN_USERNAME
    )
    if existing is not None:
        return None

    user = create_user(
        db,
        UserCreate(
            full_name=settings.DEFAULT_ADMIN_FULL_NAME,
            username=settings.DEFAULT_ADMIN_USERNAME,
            email=settings.DEFAULT_ADMIN_EMAIL,
            password=settings.DEFAULT_ADMIN_PASSWORD,
            role=UserRole.ADMIN,
        ),
    )
    logger.warning(
        "Varsayılan admin kullanıcısı otomatik oluşturuldu (username=%s, email=%s). "
        "Güvenlik için ilk girişten sonra şifreyi değiştirin.",
        user.username,
        user.email,
    )
    return user
