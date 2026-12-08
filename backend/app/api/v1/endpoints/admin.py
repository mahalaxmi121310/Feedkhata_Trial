import secrets
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.api.envelope import ok
from app.core.config import get_settings
from app.core.errors import CONFLICT, NOT_FOUND, UNAUTHORIZED, VALIDATION_ERROR, AppError
from app.core.security import create_admin_token, hash_password
from app.db.session import get_db
from app.dependencies import require_superadmin
from app.models import RefreshToken, Shop, User

router = APIRouter()


class AdminLoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class CreateUserIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    shop_name: str = Field(min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=20)
    role: str = Field(default="owner", max_length=40)


class UpdateUserStatusIn(BaseModel):
    is_active: bool


class ResetPasswordIn(BaseModel):
    new_password: str = Field(min_length=12, max_length=128)


def _serialize_user(user: User, shop_name: str) -> dict:
    return {
        "id": str(user.id),
        "shop_id": str(user.shop_id),
        "shop_name": shop_name,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "updated_at": user.updated_at.isoformat() if user.updated_at else None,
    }


@router.post("/login")
def admin_login(payload: AdminLoginIn):
    settings = get_settings()
    if not settings.admin_password:
        raise AppError(
            UNAUTHORIZED,
            "Admin credentials are not configured on the server",
            status_code=503,
        )
    email_ok = secrets.compare_digest(payload.email.lower(), settings.admin_email.lower())
    password_ok = secrets.compare_digest(payload.password, settings.admin_password)
    if not (email_ok and password_ok):
        raise AppError(UNAUTHORIZED, "Invalid admin email or password", status_code=401)

    token = create_admin_token(settings.admin_email.lower())
    return ok(
        {
            "access_token": token,
            "token_type": "bearer",
            "expires_in": settings.admin_token_expire_minutes * 60,
            "email": settings.admin_email.lower(),
        }
    )


@router.get("/users")
def list_users(
    search: str | None = Query(default=None),
    status: str = Query(default="all", pattern="^(all|active|blocked)$"),
    db: Session = Depends(get_db),
    _admin: str = Depends(require_superadmin),
):
    stmt = (
        select(User, Shop.name)
        .join(Shop, Shop.id == User.shop_id)
        .order_by(User.created_at.desc())
    )
    if status == "active":
        stmt = stmt.where(User.is_active.is_(True))
    elif status == "blocked":
        stmt = stmt.where(User.is_active.is_(False))

    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                User.name.ilike(q),
                User.email.ilike(q),
                Shop.name.ilike(q),
                User.phone.ilike(q),
            )
        )

    rows = db.execute(stmt).all()
    total = db.scalar(select(func.count(User.id))) or 0
    active_count = db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0
    blocked_count = total - active_count

    return ok(
        {
            "items": [_serialize_user(user, shop_name) for user, shop_name in rows],
            "summary": {
                "total": total,
                "active": active_count,
                "blocked": blocked_count,
            },
        }
    )


@router.post("/users", status_code=201)
def create_user(
    payload: CreateUserIn,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_superadmin),
):
    email = payload.email.lower().strip()
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        raise AppError(CONFLICT, "A login with this email already exists", status_code=409)

    try:
        pw_hash = hash_password(payload.password)
    except ValueError as exc:
        raise AppError(VALIDATION_ERROR, str(exc), status_code=422) from exc

    shop = Shop(
        name=payload.shop_name.strip(),
        owner_name=payload.name.strip(),
        phone=payload.phone.strip() if payload.phone else None,
    )
    db.add(shop)
    db.flush()

    user = User(
        shop_id=shop.id,
        name=payload.name.strip(),
        email=email,
        phone=payload.phone.strip() if payload.phone else None,
        password_hash=pw_hash,
        role=payload.role.strip() or "owner",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return ok(_serialize_user(user, shop.name), status_code=201)


@router.patch("/users/{user_id}/status")
def update_user_status(
    user_id: UUID,
    payload: UpdateUserStatusIn,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_superadmin),
):
    user = db.get(User, user_id)
    if not user:
        raise AppError(NOT_FOUND, "User not found", status_code=404)

    user.is_active = payload.is_active
    if not payload.is_active:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )
    db.commit()
    db.refresh(user)
    shop = db.get(Shop, user.shop_id)
    return ok(_serialize_user(user, shop.name if shop else ""))


@router.post("/users/{user_id}/reset-password")
def reset_user_password(
    user_id: UUID,
    payload: ResetPasswordIn,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_superadmin),
):
    user = db.get(User, user_id)
    if not user:
        raise AppError(NOT_FOUND, "User not found", status_code=404)

    try:
        user.password_hash = hash_password(payload.new_password)
    except ValueError as exc:
        raise AppError(VALIDATION_ERROR, str(exc), status_code=422) from exc

    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    db.commit()
    return ok({"reset": True, "user_id": str(user.id)})
