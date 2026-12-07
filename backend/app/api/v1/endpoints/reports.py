from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.envelope import ok
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import User
from app.services import reports as reports_service

router = APIRouter()


def _range(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
):
    return from_date, to_date


@router.get("/sales-summary")
def sales_summary(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(reports_service.sales_summary(db, user.shop_id, from_date, to_date))


@router.get("/purchase-summary")
def purchase_summary(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(reports_service.purchase_summary(db, user.shop_id, from_date, to_date))


@router.get("/profit")
def profit(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(reports_service.profit_report(db, user.shop_id, from_date, to_date))


@router.get("/top-products")
def top_products(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(reports_service.top_products(db, user.shop_id, from_date, to_date))


@router.get("/top-customers")
def top_customers(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(reports_service.top_customers(db, user.shop_id, from_date, to_date))


@router.get("/dues")
def dues(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(reports_service.dues_report(db, user.shop_id))


@router.get("/low-stock")
def low_stock(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(reports_service.low_stock_report(db, user.shop_id))


@router.get("/stock-valuation")
def stock_valuation(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(reports_service.stock_valuation(db, user.shop_id))


@router.get("/batch-wise-sales")
def batch_wise_sales(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(reports_service.batch_wise_sales(db, user.shop_id, from_date, to_date))
