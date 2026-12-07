from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.envelope import ok
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas import ProductIn, ProductStatusIn, StockAdjustmentIn
from app.services import products as product_service

router = APIRouter()
adjustments = APIRouter()


@router.get("")
def list_products(
    search: str | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows, total = product_service.list_products(db, user.shop_id, search=search, page=page, limit=limit)
    return ok(rows, meta={"page": page, "limit": limit, "total": total})


@router.post("")
def create_product(payload: ProductIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(product_service.create_product(db, user, payload), status_code=201)


@router.get("/{product_id}")
def get_product(product_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(product_service.get_product(db, user.shop_id, product_id))


@router.put("/{product_id}")
def update_product(
    product_id: UUID,
    payload: ProductIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(product_service.update_product(db, user, product_id, payload))


@router.patch("/{product_id}/status")
def product_status(
    product_id: UUID,
    payload: ProductStatusIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(product_service.set_product_status(db, user, product_id, payload.is_active))


@router.get("/{product_id}/batches")
def product_batches(
    product_id: UUID,
    active: bool | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(product_service.list_batches(db, user.shop_id, product_id, active=active))


@router.get("/{product_id}/stock-history")
def product_stock_history(
    product_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(product_service.stock_history(db, user.shop_id, product_id))


@adjustments.post("")
def create_adjustment(
    payload: StockAdjustmentIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(product_service.create_adjustment(db, user, payload), status_code=201)
