from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import money
from app.models import (
    Batch,
    BookDirection,
    CashBookEntry,
    Customer,
    PaymentMode,
    Product,
    Purchase,
    Sale,
    Shop,
    Supplier,
)
from app.services.products import serialize_product


def dashboard(db: Session, shop_id: UUID) -> dict:
    today = date.today()
    month_start = today.replace(day=1)
    shop = db.get(Shop, shop_id)

    sales_today = db.scalars(
        select(Sale).where(Sale.shop_id == shop_id, Sale.deleted_at.is_(None), Sale.sale_date == today)
    ).all()
    today_sales = money(sum((s.total_amount for s in sales_today), Decimal("0")))

    customers = db.scalars(
        select(Customer).where(Customer.shop_id == shop_id, Customer.deleted_at.is_(None))
    ).all()
    total_dues = money(sum((c.due_amount for c in customers), Decimal("0")))

    products = db.scalars(
        select(Product).where(Product.shop_id == shop_id, Product.deleted_at.is_(None), Product.is_active.is_(True))
    ).all()
    low_stock_products = []
    for p in products:
        data = serialize_product(db, p)
        if data["is_low_stock"]:
            low_stock_products.append(data)

    month_sales = db.scalars(
        select(Sale).where(
            Sale.shop_id == shop_id,
            Sale.deleted_at.is_(None),
            Sale.sale_date >= month_start,
            Sale.sale_date <= today,
        )
    ).all()
    month_profit = money(sum((s.profit for s in month_sales), Decimal("0")))

    batches = db.scalars(
        select(Batch).where(Batch.shop_id == shop_id, Batch.qty_remaining > 0)
    ).all()
    stock_value = money(sum((b.qty_remaining * b.purchase_price for b in batches), Decimal("0")))

    def balance(mode: PaymentMode) -> Decimal:
        opening = money(shop.opening_cash if mode == PaymentMode.CASH else shop.opening_upi)
        rows = db.scalars(
            select(CashBookEntry).where(CashBookEntry.shop_id == shop_id, CashBookEntry.mode == mode)
        ).all()
        for r in rows:
            opening = money(opening + (r.amount if r.direction == BookDirection.IN else -r.amount))
        return opening

    recent_sales = db.scalars(
        select(Sale)
        .where(Sale.shop_id == shop_id, Sale.deleted_at.is_(None))
        .order_by(Sale.created_at.desc())
        .limit(5)
    ).all()
    recent_purchases = db.scalars(
        select(Purchase)
        .where(Purchase.shop_id == shop_id, Purchase.deleted_at.is_(None))
        .order_by(Purchase.created_at.desc())
        .limit(5)
    ).all()

    customer_ids = [s.customer_id for s in recent_sales if s.customer_id]
    customers_by_id = {
        c.id: c
        for c in db.scalars(select(Customer).where(Customer.id.in_(customer_ids or [shop_id]))).all()
    }
    supplier_ids = [p.supplier_id for p in recent_purchases]
    suppliers_by_id = {
        s.id: s
        for s in db.scalars(select(Supplier).where(Supplier.id.in_(supplier_ids or [shop_id]))).all()
    }

    recent = []
    for s in recent_sales:
        party = None
        if s.customer_id and s.customer_id in customers_by_id:
            party = customers_by_id[s.customer_id].name
        elif s.customer_id is None:
            party = "Walk-in"
        created = s.created_at.isoformat() if s.created_at else s.sale_date.isoformat()
        recent.append(
            {
                "type": "sale",
                "id": str(s.id),
                "date": s.sale_date.isoformat(),
                "time": created,
                "amount": float(s.total_amount),
                "label": s.invoice_no,
                "party": party,
                "payment_mode": s.payment_mode.value,
            }
        )
    for p in recent_purchases:
        party = suppliers_by_id[p.supplier_id].name if p.supplier_id in suppliers_by_id else None
        created = p.created_at.isoformat() if p.created_at else p.purchase_date.isoformat()
        recent.append(
            {
                "type": "purchase",
                "id": str(p.id),
                "date": p.purchase_date.isoformat(),
                "time": created,
                "amount": float(p.total_amount),
                "label": p.invoice_no or "Purchase",
                "party": party,
                "payment_mode": p.payment_mode.value,
            }
        )
    recent.sort(key=lambda x: x["time"], reverse=True)

    return {
        "today_sales": float(today_sales),
        "total_dues": float(total_dues),
        "low_stock_count": len(low_stock_products),
        "cash_balance": float(balance(PaymentMode.CASH)),
        "upi_balance": float(balance(PaymentMode.UPI)),
        "month_profit": float(month_profit),
        "stock_value": float(stock_value),
        "recent_transactions": recent[:5],
        "low_stock_products": low_stock_products,
    }
