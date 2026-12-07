from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import Sale, Purchase, User
from app.schemas import SaleIn, PurchaseIn
from app.services.transactions import create_sale, create_purchase

sales = APIRouter()
purchases = APIRouter()

@sales.post("", status_code=201)
def post_sale(data: SaleIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sale = create_sale(db, user, data)
    return {"id": str(sale.id), "total": sale.total, "amount_paid": sale.amount_paid, "due_amount": sale.due_amount, "status": sale.status}

@sales.get("")
def list_sales(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(Sale).options(selectinload(Sale.items)).where(Sale.shop_id == user.shop_id).order_by(Sale.created_at.desc()).offset(skip).limit(min(limit,200))).all()
    return [{"id": str(x.id), "customer_id": str(x.customer_id) if x.customer_id else None, "total": x.total, "amount_paid": x.amount_paid, "due_amount": x.due_amount, "status": x.status, "created_at": x.created_at} for x in rows]

@sales.get("/{sale_id}")
def get_sale(sale_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    x = db.scalar(select(Sale).options(selectinload(Sale.items)).where(Sale.id == sale_id, Sale.shop_id == user.shop_id))
    if not x: raise HTTPException(404, "Sale not found")
    return {"id": str(x.id), "total": x.total, "amount_paid": x.amount_paid, "due_amount": x.due_amount, "status": x.status, "items": [{"product_id": str(i.product_id), "quantity": i.quantity, "unit_price": i.unit_price, "line_total": i.line_total} for i in x.items]}

@purchases.post("", status_code=201)
def post_purchase(data: PurchaseIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    x = create_purchase(db, user, data)
    return {"id": str(x.id), "total": x.total, "amount_paid": x.amount_paid, "payable_amount": x.payable_amount}

@purchases.get("")
def list_purchases(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(Purchase).where(Purchase.shop_id == user.shop_id).order_by(Purchase.created_at.desc()).offset(skip).limit(min(limit,200))).all()
    return [{"id": str(x.id), "supplier_id": str(x.supplier_id), "total": x.total, "amount_paid": x.amount_paid, "payable_amount": x.payable_amount, "created_at": x.created_at} for x in rows]
