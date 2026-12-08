from uuid import UUID

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import UNAUTHORIZED, AppError
from app.core.security import ALGORITHM
from app.db.session import get_db
from app.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITHM])
        if payload.get("type") not in (None, "access"):
            raise AppError(UNAUTHORIZED, "Invalid access token", status_code=401)
        user_id = UUID(payload.get("sub", ""))
    except (JWTError, ValueError, TypeError) as exc:
        raise AppError(UNAUTHORIZED, "Invalid authentication credentials", status_code=401) from exc
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise AppError(UNAUTHORIZED, "Inactive or missing user", status_code=401)
    return user


def require_superadmin(token: str = Depends(oauth2_scheme)) -> str:
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITHM])
        if payload.get("type") != "admin" or payload.get("role") != "superadmin":
            raise AppError(UNAUTHORIZED, "Admin credentials required", status_code=401)
        subject = payload.get("sub")
        if not subject:
            raise AppError(UNAUTHORIZED, "Invalid admin token", status_code=401)
        return str(subject)
    except JWTError as exc:
        raise AppError(UNAUTHORIZED, "Invalid admin credentials", status_code=401) from exc
