from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.envelope import ok
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import PaymentMode, User
from app.services import books as books_service

router = APIRouter()


@router.get("/cash")
def cash_book(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(books_service.book_entries(db, user.shop_id, PaymentMode.CASH, from_date=from_date, to_date=to_date))


@router.get("/upi")
def upi_book(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(books_service.book_entries(db, user.shop_id, PaymentMode.UPI, from_date=from_date, to_date=to_date))


@router.get("/credit")
def credit_book(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(books_service.credit_ledger(db, user.shop_id))
