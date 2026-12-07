from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.envelope import ok
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import PartyType, User
from app.schemas import PartyPaymentIn, SupplierIn
from app.services import idempotency, parties, payments

router = APIRouter()


@router.get("")
def list_suppliers(
    search: str | None = None,
    has_due: bool | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows, total = parties.list_suppliers(
        db, user.shop_id, search=search, has_due=has_due, page=page, limit=limit
    )
    return ok(rows, meta={"page": page, "limit": limit, "total": total})


@router.post("")
def create_supplier(
    payload: SupplierIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(parties.create_supplier(db, user, payload), status_code=201)


@router.get("/{supplier_id}")
def get_supplier(supplier_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(parties.get_supplier(db, user.shop_id, supplier_id))


@router.put("/{supplier_id}")
def update_supplier(
    supplier_id: UUID,
    payload: SupplierIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(parties.update_supplier(db, user, supplier_id, payload))


@router.delete("/{supplier_id}")
def delete_supplier(supplier_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(parties.delete_supplier(db, user, supplier_id))


@router.get("/{supplier_id}/ledger")
def supplier_ledger(supplier_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    parties.get_supplier(db, user.shop_id, supplier_id)
    return ok(parties.party_ledger(db, user.shop_id, PartyType.SUPPLIER, supplier_id))


@router.get("/{supplier_id}/purchases")
def supplier_purchases(supplier_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(parties.supplier_purchases(db, user.shop_id, supplier_id))


@router.post("/{supplier_id}/payments")
def supplier_payment(
    supplier_id: UUID,
    payload: PartyPaymentIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    if idempotency_key:
        cached = idempotency.get_cached_response(db, user.shop_id, idempotency_key)
        if cached:
            return JSONResponse(status_code=cached.response_status, content=__import__("json").loads(cached.response_body))
    data = payments.pay_supplier(db, user, supplier_id, payload)
    body = {"success": True, "data": data}
    if idempotency_key:
        idempotency.store_response(
            db,
            shop_id=user.shop_id,
            key=idempotency_key,
            method="POST",
            path=f"/suppliers/{supplier_id}/payments",
            status_code=201,
            body=body,
        )
    return ok(data, status_code=201)
