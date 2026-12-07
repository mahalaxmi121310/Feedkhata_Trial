import json
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.envelope import ok
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import PaymentMode, User
from app.schemas import PurchaseIn
from app.services import idempotency, purchases as purchase_service

router = APIRouter()


@router.get("")
def list_purchases(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=500),
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    supplier_id: UUID | None = None,
    payment_mode: PaymentMode | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows, total = purchase_service.list_purchases(
        db,
        user.shop_id,
        page=page,
        limit=limit,
        from_date=from_date,
        to_date=to_date,
        supplier_id=supplier_id,
        payment_mode=payment_mode,
    )
    return ok(rows, meta={"page": page, "limit": limit, "total": total})


@router.post("")
def create_purchase(
    payload: PurchaseIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    if idempotency_key:
        cached = idempotency.get_cached_response(db, user.shop_id, idempotency_key)
        if cached:
            return JSONResponse(status_code=cached.response_status, content=json.loads(cached.response_body))
    data = purchase_service.create_purchase(db, user, payload)
    body = {"success": True, "data": data}
    if idempotency_key:
        idempotency.store_response(
            db,
            shop_id=user.shop_id,
            key=idempotency_key,
            method="POST",
            path="/purchases",
            status_code=201,
            body=body,
        )
    return ok(data, status_code=201)


@router.get("/{purchase_id}")
def get_purchase(purchase_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(purchase_service.get_purchase(db, user.shop_id, purchase_id))


@router.put("/{purchase_id}")
def update_purchase(
    purchase_id: UUID,
    payload: PurchaseIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(purchase_service.update_purchase(db, user, purchase_id, payload))


@router.delete("/{purchase_id}")
def delete_purchase(purchase_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(purchase_service.delete_purchase(db, user, purchase_id))
