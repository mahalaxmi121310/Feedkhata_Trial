import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from jose import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

password_hash = PasswordHash.recommended()
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters")
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)


def create_access_token(subject: str) -> str:
    settings = get_settings()
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    return jwt.encode(
        {"sub": subject, "type": "access", "exp": expires},
        settings.secret_key,
        algorithm=ALGORITHM,
    )


def create_admin_token(subject: str) -> str:
    settings = get_settings()
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.admin_token_expire_minutes)
    return jwt.encode(
        {"sub": subject, "type": "admin", "role": "superadmin", "exp": expires},
        settings.secret_key,
        algorithm=ALGORITHM,
    )


def create_refresh_token() -> tuple[str, str, datetime]:
    """Return raw token, sha256 hash, and expiry."""
    settings = get_settings()
    raw = secrets.token_urlsafe(48)
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    expires = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    return raw, token_hash, expires


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()
