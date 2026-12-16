"""Pydantic schemas for INDEX_0 authentication requests and responses."""

import re
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from app.core.password import MAX_BCRYPT_PASSWORD_BYTES

_EMAIL_REGEX = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)
MIN_PASSWORD_LENGTH = 8


def _validate_and_normalize_email(value: str) -> str:
    normalized = value.strip().lower()
    if not normalized or len(normalized) > 320 or not _EMAIL_REGEX.fullmatch(normalized):
        raise ValueError("Invalid email address format.")
    local_part, domain_part = normalized.split("@", 1)
    if len(local_part) > 64 or len(domain_part) > 255 or ".." in local_part:
        raise ValueError("Invalid email address format.")
    return normalized


NormalizedEmail = Annotated[str, AfterValidator(_validate_and_normalize_email)]


class RegisterRequest(BaseModel):
    """Public user registration payload."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=255)
    email: NormalizedEmail
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_BCRYPT_PASSWORD_BYTES)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        """Strip whitespace and ensure full_name is not blank."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Full name must not be blank.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        """Enforce non-blank password and bcrypt's 72-byte UTF-8 maximum."""
        if not value.strip():
            raise ValueError("Password must not be blank.")
        if len(value.encode("utf-8")) > MAX_BCRYPT_PASSWORD_BYTES:
            raise ValueError(
                f"Password must not exceed {MAX_BCRYPT_PASSWORD_BYTES} bytes."
            )
        return value


class LoginRequest(BaseModel):
    """User login credentials payload."""

    model_config = ConfigDict(extra="forbid")

    email: NormalizedEmail
    password: str = Field(min_length=1, max_length=256)


class RefreshTokenRequest(BaseModel):
    """Refresh-token exchange payload."""

    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=1)


class TokenResponse(BaseModel):
    """Access and refresh JWT pair returned upon authentication."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class AccessTokenResponse(BaseModel):
    """New access token returned upon refresh."""

    access_token: str
    token_type: str = "bearer"


class UserPublic(BaseModel):
    """Public user representation omitting sensitive credential fields."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime
