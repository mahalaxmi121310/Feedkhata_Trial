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
from app.schemas import SaleIn
from app.services import idempotency, sales as sales_service

router = APIRouter()


@router.get("")
def list_sales(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=500),
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    payment_mode: PaymentMode | None = None,
    customer_id: UUID | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows, total, total_amount = sales_service.list_sales(
        db,
        user.shop_id,
        page=page,
        limit=limit,
        from_date=from_date,
        to_date=to_date,
        payment_mode=payment_mode,
        customer_id=customer_id,
    )
    return ok(
        rows,
        meta={"page": page, "limit": limit, "total": total, "total_amount": total_amount},
    )


@router.post("/preview")
def preview_sale(payload: SaleIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        data = sales_service.preview_or_create_sale(db, user, payload, persist=False)
        return ok(data)
    finally:
        db.rollback()


@router.post("")
def create_sale(
    payload: SaleIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    if idempotency_key:
        cached = idempotency.get_cached_response(db, user.shop_id, idempotency_key)
        if cached:
            return JSONResponse(status_code=cached.response_status, content=json.loads(cached.response_body))
    data = sales_service.preview_or_create_sale(db, user, payload, persist=True)
    body = {"success": True, "data": data}
    if idempotency_key:
        idempotency.store_response(
            db,
            shop_id=user.shop_id,
            key=idempotency_key,
            method="POST",
            path="/sales",
            status_code=201,
            body=body,
        )
    return ok(data, status_code=201)


@router.get("/{sale_id}")
def get_sale(sale_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(sales_service.get_sale(db, user.shop_id, sale_id))


@router.delete("/{sale_id}")
def void_sale(sale_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(sales_service.void_sale(db, user, sale_id))
