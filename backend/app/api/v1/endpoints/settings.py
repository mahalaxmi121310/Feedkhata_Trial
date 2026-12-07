from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.envelope import ok
from app.core.errors import NOT_FOUND, AppError
from app.core.money import money
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import Shop, User
from app.schemas import SettingsIn

router = APIRouter()


@router.get("")
def get_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    shop = db.get(Shop, user.shop_id)
    if not shop:
        raise AppError(NOT_FOUND, "Shop not found", status_code=404)
    return ok(
        {
            "name": shop.name,
            "owner_name": shop.owner_name,
            "phone": shop.phone,
            "opening_cash": float(shop.opening_cash),
            "opening_upi": float(shop.opening_upi),
            "language": shop.language,
        }
    )


@router.put("")
def update_settings(
    payload: SettingsIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    shop = db.get(Shop, user.shop_id)
    if not shop:
        raise AppError(NOT_FOUND, "Shop not found", status_code=404)
    if payload.name is not None:
        shop.name = payload.name
    if payload.owner_name is not None:
        shop.owner_name = payload.owner_name
    if payload.phone is not None:
        shop.phone = payload.phone
    if payload.opening_cash is not None:
        shop.opening_cash = money(payload.opening_cash)
    if payload.opening_upi is not None:
        shop.opening_upi = money(payload.opening_upi)
    if payload.language is not None:
        shop.language = payload.language
    db.commit()
    return get_settings(db=db, user=user)
