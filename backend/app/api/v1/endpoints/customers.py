from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.envelope import ok
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import PartyType, User
from app.schemas import CustomerIn, PartyPaymentIn
from app.services import idempotency, parties, payments

router = APIRouter()


@router.get("")
def list_customers(
    search: str | None = None,
    has_due: bool | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows, total = parties.list_customers(
        db, user.shop_id, search=search, has_due=has_due, page=page, limit=limit
    )
    return ok(rows, meta={"page": page, "limit": limit, "total": total})


@router.post("")
def create_customer(
    payload: CustomerIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(parties.create_customer(db, user, payload), status_code=201)


@router.get("/{customer_id}")
def get_customer(customer_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(parties.get_customer(db, user.shop_id, customer_id))


@router.put("/{customer_id}")
def update_customer(
    customer_id: UUID,
    payload: CustomerIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(parties.update_customer(db, user, customer_id, payload))


@router.delete("/{customer_id}")
def delete_customer(customer_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(parties.delete_customer(db, user, customer_id))


@router.get("/{customer_id}/ledger")
def customer_ledger(customer_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    parties.get_customer(db, user.shop_id, customer_id)
    return ok(parties.party_ledger(db, user.shop_id, PartyType.CUSTOMER, customer_id))


@router.get("/{customer_id}/sales")
def customer_sales(customer_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(parties.customer_sales(db, user.shop_id, customer_id))


@router.post("/{customer_id}/payments")
def customer_payment(
    customer_id: UUID,
    payload: PartyPaymentIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    if idempotency_key:
        cached = idempotency.get_cached_response(db, user.shop_id, idempotency_key)
        if cached:
            return JSONResponse(status_code=cached.response_status, content=__import__("json").loads(cached.response_body))
    data = payments.receive_customer_payment(db, user, customer_id, payload)
    body = {"success": True, "data": data}
    if idempotency_key:
        idempotency.store_response(
            db,
            shop_id=user.shop_id,
            key=idempotency_key,
            method="POST",
            path=f"/customers/{customer_id}/payments",
            status_code=201,
            body=body,
        )
    return ok(data, status_code=201)
