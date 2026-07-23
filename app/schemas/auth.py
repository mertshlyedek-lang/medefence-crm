"""Kimlik doğrulama (authentication) ile ilgili Pydantic şemaları."""
from pydantic import BaseModel


class Token(BaseModel):
    """`/auth/login` başarılı olduğunda dönen JWT erişim token'ı."""

    access_token: str
    token_type: str = "bearer"


class TokenPayload(BaseModel):
    """JWT içeriğinin (payload) şemaya dökülmüş hali (dokümantasyon amaçlı)."""

    sub: str | None = None
    role: str | None = None
    exp: int | None = None
