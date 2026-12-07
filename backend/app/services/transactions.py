from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import (
    Customer, Supplier, Product, Sale, SaleItem, Purchase, PurchaseItem,
    StockMovement, Payment, LedgerEntry, PaymentMode, LedgerKind, User
)

CENT = Decimal("0.01")
def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)

def create_sale(db: Session, user: User, data):
    if data.customer_id:
        customer = db.scalar(select(Customer).where(Customer.id == data.customer_id, Customer.shop_id == user.shop_id, Customer.is_active.is_(True)))
        if not customer:
            raise HTTPException(404, "Customer not found")
    elif data.payment_mode == PaymentMode.CREDIT:
        raise HTTPException(400, "Walk-in customers cannot buy on credit")

    try:
        product_ids = {item.product_id for item in data.items}
        products = db.scalars(select(Product).where(Product.id.in_(product_ids), Product.shop_id == user.shop_id, Product.is_active.is_(True)).with_for_update()).all()
        by_id = {p.id: p for p in products}
        if len(by_id) != len(product_ids):
            raise HTTPException(404, "One or more products were not found")
        subtotal = Decimal("0")
        lines = []
        for item in data.items:
            p = by_id[item.product_id]
            if p.stock_qty < item.quantity:
                raise HTTPException(409, f"Insufficient stock for {p.name}")
            price = item.unit_price if item.unit_price is not None else p.selling_price
            line_total = money(price * item.quantity)
            subtotal += line_total
            lines.append((p, item.quantity, price, line_total))
        subtotal = money(subtotal)
        if data.discount > subtotal:
            raise HTTPException(400, "Discount cannot exceed subtotal")
        total = money(subtotal - data.discount)
        if data.amount_paid > total:
            raise HTTPException(400, "Amount paid cannot exceed sale total")
        if data.payment_mode == PaymentMode.CREDIT and data.amount_paid != 0:
            raise HTTPException(400, "Choose Cash or UPI for a partial payment; Credit is for fully unpaid sales")
        due = money(total - data.amount_paid)
        if due > 0 and data.customer_id is None:
            raise HTTPException(400, "A registered customer is required when any sale amount remains due")
        sale = Sale(shop_id=user.shop_id, customer_id=data.customer_id, subtotal=subtotal, discount=data.discount, total=total, amount_paid=data.amount_paid, due_amount=due)
        db.add(sale)
        db.flush()
        for p, qty, price, line_total in lines:
            p.stock_qty -= qty
            db.add(SaleItem(sale_id=sale.id, product_id=p.id, quantity=qty, unit_price=price, unit_cost_snapshot=p.buying_price, line_total=line_total))
            db.add(StockMovement(shop_id=user.shop_id, product_id=p.id, quantity_delta=-qty, reason="sale", reference_id=sale.id))
        if due > 0:
            db.add(LedgerEntry(shop_id=user.shop_id, customer_id=data.customer_id, kind=LedgerKind.SALE_DUE, debit=due, reference_id=sale.id, note="Sale due"))
        if data.amount_paid > 0:
            db.add(Payment(shop_id=user.shop_id, customer_id=data.customer_id, amount=data.amount_paid, mode=data.payment_mode, direction="in", note=f"Sale {sale.id}"))
        db.commit()
        db.refresh(sale)
        return sale
    except Exception:
        db.rollback()
        raise

def create_purchase(db: Session, user: User, data):
    supplier = db.scalar(select(Supplier).where(Supplier.id == data.supplier_id, Supplier.shop_id == user.shop_id, Supplier.is_active.is_(True)))
    if not supplier:
        raise HTTPException(404, "Supplier not found")
    if data.payment_mode == PaymentMode.CREDIT and data.amount_paid != 0:
        raise HTTPException(400, "For a partial supplier payment, use Cash or UPI")
    try:
        ids = {x.product_id for x in data.items}
        products = db.scalars(select(Product).where(Product.id.in_(ids), Product.shop_id == user.shop_id, Product.is_active.is_(True)).with_for_update()).all()
        by_id = {p.id: p for p in products}
        if len(by_id) != len(ids):
            raise HTTPException(404, "One or more products were not found")
        total = Decimal("0")
        lines = []
        for item in data.items:
            p = by_id[item.product_id]
            line = money(item.quantity * item.unit_cost)
            total += line
            lines.append((p, item, line))
        total = money(total)
        if data.amount_paid > total:
            raise HTTPException(400, "Amount paid cannot exceed purchase total")
        payable = money(total - data.amount_paid)
        purchase = Purchase(shop_id=user.shop_id, supplier_id=data.supplier_id, total=total, amount_paid=data.amount_paid, payable_amount=payable)
        db.add(purchase)
        db.flush()
        for p, item, line in lines:
            p.stock_qty += item.quantity
            p.buying_price = item.unit_cost
            db.add(PurchaseItem(purchase_id=purchase.id, product_id=p.id, quantity=item.quantity, unit_cost=item.unit_cost, line_total=line))
            db.add(StockMovement(shop_id=user.shop_id, product_id=p.id, quantity_delta=item.quantity, reason="purchase", reference_id=purchase.id))
        if payable > 0:
            db.add(LedgerEntry(shop_id=user.shop_id, supplier_id=data.supplier_id, kind=LedgerKind.PURCHASE_PAYABLE, credit=payable, reference_id=purchase.id, note="Purchase payable"))
        if data.amount_paid > 0:
            db.add(Payment(shop_id=user.shop_id, supplier_id=data.supplier_id, amount=data.amount_paid, mode=data.payment_mode, direction="out", note=f"Purchase {purchase.id}"))
        db.commit()
        db.refresh(purchase)
        return purchase
    except Exception:
        db.rollback()
        raise
