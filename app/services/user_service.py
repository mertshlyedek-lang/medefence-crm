"""Kullanıcı yönetimi ve kimlik doğrulama ile ilgili iş mantığı."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import get_password_hash, verify_password
from app.models.user import User
from app.schemas.user import UserCreate


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.execute(
        select(User).where(User.username == username)
    ).scalar_one_or_none()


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
