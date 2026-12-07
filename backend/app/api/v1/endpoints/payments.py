from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import Customer, Supplier, Payment, LedgerEntry, LedgerKind, User
from app.schemas import ReceivePaymentIn, PaySupplierIn

router = APIRouter()

@router.post("/receive", status_code=201)
def receive_payment(data: ReceivePaymentIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    customer = db.scalar(select(Customer).where(Customer.id == data.customer_id, Customer.shop_id == user.shop_id, Customer.is_active.is_(True)))
    if not customer: raise HTTPException(404, "Customer not found")
    db.add(Payment(shop_id=user.shop_id, customer_id=customer.id, amount=data.amount, mode=data.mode, direction="in", note=data.note))
    db.add(LedgerEntry(shop_id=user.shop_id, customer_id=customer.id, kind=LedgerKind.CUSTOMER_RECEIPT, credit=data.amount, note=data.note))
    db.commit()
    return {"message": "Customer payment recorded", "amount": data.amount}

@router.post("/pay-supplier", status_code=201)
def pay_supplier(data: PaySupplierIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    supplier = db.scalar(select(Supplier).where(Supplier.id == data.supplier_id, Supplier.shop_id == user.shop_id, Supplier.is_active.is_(True)))
    if not supplier: raise HTTPException(404, "Supplier not found")
    db.add(Payment(shop_id=user.shop_id, supplier_id=supplier.id, amount=data.amount, mode=data.mode, direction="out", note=data.note))
    db.add(LedgerEntry(shop_id=user.shop_id, supplier_id=supplier.id, kind=LedgerKind.SUPPLIER_PAYMENT, debit=data.amount, note=data.note))
    db.commit()
    return {"message": "Supplier payment recorded", "amount": data.amount}
