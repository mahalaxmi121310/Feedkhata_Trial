from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.envelope import ok
from app.core.config import get_settings
from app.core.errors import UNAUTHORIZED, AppError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_token,
    verify_password,
)
from app.db.session import get_db
from app.dependencies import get_current_user, oauth2_scheme
from app.models import RefreshToken, Shop, User
from app.schemas import RefreshIn

router = APIRouter()


@router.post("/login")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == form_data.username.lower()))
    if not user or not user.is_active or not verify_password(form_data.password, user.password_hash):
        raise AppError(UNAUTHORIZED, "Incorrect email or password", status_code=401)
    access = create_access_token(str(user.id))
    raw_refresh, refresh_hash, expires = create_refresh_token()
    db.add(RefreshToken(user_id=user.id, token_hash=refresh_hash, expires_at=expires))
    db.commit()
    # OAuth2PasswordBearer / Swagger expects access_token at top level for Authorize.
    # Spec envelope wraps the same payload under data for app clients.
    settings = get_settings()
    payload = {
        "access_token": access,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
    }
    return {
        **payload,
        "success": True,
        "data": payload,
    }


@router.post("/refresh")
def refresh(payload: RefreshIn, db: Session = Depends(get_db)):
    token_hash = hash_token(payload.refresh_token)
    row = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked_at.is_(None),
        )
    )
    if not row or row.expires_at < datetime.now(timezone.utc):
        raise AppError(UNAUTHORIZED, "Invalid refresh token", status_code=401)
    user = db.get(User, row.user_id)
    if not user or not user.is_active:
        raise AppError(UNAUTHORIZED, "Inactive user", status_code=401)
    row.revoked_at = datetime.now(timezone.utc)
    access = create_access_token(str(user.id))
    raw_refresh, refresh_hash, expires = create_refresh_token()
    db.add(RefreshToken(user_id=user.id, token_hash=refresh_hash, expires_at=expires))
    db.commit()
    settings = get_settings()
    return ok(
        {
            "access_token": access,
            "refresh_token": raw_refresh,
            "token_type": "bearer",
            "expires_in": settings.access_token_expire_minutes * 60,
        }
    )


@router.post("/logout")
def logout(
    payload: RefreshIn,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
    _token: str = Depends(oauth2_scheme),
):
    token_hash = hash_token(payload.refresh_token)
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if row and row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return ok({"logged_out": True})


def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    shop = db.get(Shop, user.shop_id)
    return ok(
        {
            "id": str(user.id),
            "name": user.name,
            "email": user.email,
            "phone": user.phone,
            "role": user.role,
            "shop_id": str(user.shop_id),
            "shop_name": shop.name if shop else "",
        }
    )
