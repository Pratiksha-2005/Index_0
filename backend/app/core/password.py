"""Password hashing and verification helpers using bcrypt via Passlib."""

from passlib.context import CryptContext
from passlib.exc import UnknownHashError

MAX_BCRYPT_PASSWORD_BYTES = 72

_password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt with a random per-hash salt."""
    if not password:
        raise ValueError("Password must not be empty.")
    if len(password.encode("utf-8")) > MAX_BCRYPT_PASSWORD_BYTES:
        raise ValueError(
            f"Password exceeds maximum bcrypt length of {MAX_BCRYPT_PASSWORD_BYTES} bytes."
        )
    return _password_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash safely."""
    if not plain_password or not hashed_password:
        return False
    try:
        return _password_context.verify(plain_password, hashed_password)
    except (UnknownHashError, ValueError, TypeError):
        return False
