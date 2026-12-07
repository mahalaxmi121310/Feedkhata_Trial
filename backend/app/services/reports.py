from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import money
from app.models import (
    Batch,
    Customer,
    PaymentMode,
    Product,
    Purchase,
    Sale,
    SaleAllocation,
    SaleItem,
    Supplier,
)
from app.services.products import serialize_product


def _sales(db: Session, shop_id: UUID, from_date: date | None, to_date: date | None):
    q = select(Sale).where(Sale.shop_id == shop_id, Sale.deleted_at.is_(None))
    if from_date:
        q = q.where(Sale.sale_date >= from_date)
    if to_date:
        q = q.where(Sale.sale_date <= to_date)
    return db.scalars(q).all()


def sales_summary(db: Session, shop_id: UUID, from_date: date | None, to_date: date | None) -> dict:
    rows = _sales(db, shop_id, from_date, to_date)
    by_mode = {m.value: 0.0 for m in PaymentMode}
    total = Decimal("0")
    paid = Decimal("0")
    due = Decimal("0")
    for s in rows:
        total = money(total + s.total_amount)
        paid = money(paid + s.paid_amount)
        due = money(due + s.due_amount)
        by_mode[s.payment_mode.value] = float(money(Decimal(str(by_mode[s.payment_mode.value])) + s.total_amount))
    return {
        "total": float(total),
        "count": len(rows),
        "paid": float(paid),
        "due": float(due),
        "by_payment_mode": by_mode,
    }


def purchase_summary(db: Session, shop_id: UUID, from_date: date | None, to_date: date | None) -> dict:
    q = select(Purchase).where(Purchase.shop_id == shop_id, Purchase.deleted_at.is_(None))
    if from_date:
        q = q.where(Purchase.purchase_date >= from_date)
    if to_date:
        q = q.where(Purchase.purchase_date <= to_date)
    rows = db.scalars(q).all()
    total = money(sum((p.total_amount for p in rows), Decimal("0")))
    paid = money(sum((p.paid_amount for p in rows), Decimal("0")))
    payable = money(sum((p.due_amount for p in rows), Decimal("0")))
    by_supplier: dict[UUID, dict] = {}
    for p in rows:
        bucket = by_supplier.setdefault(
            p.supplier_id,
            {"supplier_id": str(p.supplier_id), "total": Decimal("0"), "count": 0},
        )
        bucket["total"] = money(bucket["total"] + p.total_amount)
        bucket["count"] += 1
    suppliers = {
        s.id: s
        for s in db.scalars(select(Supplier).where(Supplier.id.in_(list(by_supplier) or [shop_id]))).all()
    }
    supplier_breakdown = [
        {
            "supplier_id": data["supplier_id"],
            "name": suppliers[sid].name if sid in suppliers else "",
            "total": float(data["total"]),
            "count": data["count"],
        }
        for sid, data in sorted(by_supplier.items(), key=lambda x: x[1]["total"], reverse=True)
    ]
    return {
        "total": float(total),
        "count": len(rows),
        "paid": float(paid),
        "payable": float(payable),
        "by_supplier": supplier_breakdown,
    }


def profit_report(db: Session, shop_id: UUID, from_date: date | None, to_date: date | None) -> dict:
    rows = _sales(db, shop_id, from_date, to_date)
    profit = money(sum((s.profit for s in rows), Decimal("0")))
    revenue = money(sum((s.total_amount for s in rows), Decimal("0")))
    discount = money(sum((s.discount for s in rows), Decimal("0")))
    # profit = revenue - cost  => cost = revenue - profit
    cost = money(revenue - profit)
    daily: dict[date, dict] = {}
    for s in rows:
        bucket = daily.setdefault(
            s.sale_date,
            {"date": s.sale_date.isoformat(), "revenue": Decimal("0"), "profit": Decimal("0"), "cost": Decimal("0"), "discount": Decimal("0")},
        )
        bucket["revenue"] = money(bucket["revenue"] + s.total_amount)
        bucket["profit"] = money(bucket["profit"] + s.profit)
        bucket["discount"] = money(bucket["discount"] + s.discount)
        bucket["cost"] = money(bucket["cost"] + (s.total_amount - s.profit))
    daily_series = [
        {
            "date": data["date"],
            "revenue": float(data["revenue"]),
            "profit": float(data["profit"]),
            "cost": float(data["cost"]),
            "discount": float(data["discount"]),
        }
        for _, data in sorted(daily.items(), key=lambda x: x[0])
    ]
    return {
        "revenue": float(revenue),
        "profit": float(profit),
        "cost": float(cost),
        "discount": float(discount),
        "sale_count": len(rows),
        "daily": daily_series,
    }


def top_products(db: Session, shop_id: UUID, from_date: date | None, to_date: date | None) -> list[dict]:
    sales = _sales(db, shop_id, from_date, to_date)
    sale_ids = [s.id for s in sales]
    if not sale_ids:
        return []
    items = db.scalars(select(SaleItem).where(SaleItem.sale_id.in_(sale_ids))).all()
    qty_agg: dict[UUID, Decimal] = {}
    revenue_agg: dict[UUID, Decimal] = {}
    for i in items:
        qty_agg[i.product_id] = qty_sum(qty_agg.get(i.product_id, Decimal("0")), i.qty)
        revenue_agg[i.product_id] = money(revenue_agg.get(i.product_id, Decimal("0")) + i.line_total)
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(list(qty_agg)))).all()}
    ranked = sorted(qty_agg.items(), key=lambda x: x[1], reverse=True)[:10]
    return [
        {
            "product_id": str(pid),
            "name": products[pid].name if pid in products else "",
            "qty": float(q),
            "revenue": float(revenue_agg.get(pid, Decimal("0"))),
        }
        for pid, q in ranked
    ]


def qty_sum(a: Decimal, b: Decimal) -> Decimal:
    return a + b


def top_customers(db: Session, shop_id: UUID, from_date: date | None, to_date: date | None) -> list[dict]:
    sales = [s for s in _sales(db, shop_id, from_date, to_date) if s.customer_id]
    amount_agg: dict[UUID, Decimal] = {}
    count_agg: dict[UUID, int] = {}
    for s in sales:
        amount_agg[s.customer_id] = money(amount_agg.get(s.customer_id, Decimal("0")) + s.total_amount)
        count_agg[s.customer_id] = count_agg.get(s.customer_id, 0) + 1
    customers = {
        c.id: c for c in db.scalars(select(Customer).where(Customer.id.in_(list(amount_agg) or [shop_id]))).all()
    }
    ranked = sorted(amount_agg.items(), key=lambda x: x[1], reverse=True)[:10]
    return [
        {
            "customer_id": str(cid),
            "name": customers[cid].name if cid in customers else "",
            "total_amount": float(total),
            "sale_count": count_agg.get(cid, 0),
        }
        for cid, total in ranked
    ]


def dues_report(db: Session, shop_id: UUID) -> dict:
    customers = db.scalars(
        select(Customer).where(Customer.shop_id == shop_id, Customer.deleted_at.is_(None), Customer.due_amount > 0)
    ).all()
    suppliers = db.scalars(
        select(Supplier).where(
            Supplier.shop_id == shop_id, Supplier.deleted_at.is_(None), Supplier.payable_amount > 0
        )
    ).all()
    customer_total = money(sum((c.due_amount for c in customers), Decimal("0")))
    supplier_total = money(sum((s.payable_amount for s in suppliers), Decimal("0")))
    return {
        "customers": [
            {"id": str(c.id), "name": c.name, "due_amount": float(c.due_amount)} for c in customers
        ],
        "suppliers": [
            {"id": str(s.id), "name": s.name, "payable_amount": float(s.payable_amount)} for s in suppliers
        ],
        "total_dues": float(customer_total),
        "total_payables": float(supplier_total),
    }


def low_stock_report(db: Session, shop_id: UUID) -> list[dict]:
    products = db.scalars(
        select(Product).where(Product.shop_id == shop_id, Product.deleted_at.is_(None), Product.is_active.is_(True))
    ).all()
    return [serialize_product(db, p) for p in products if serialize_product(db, p)["is_low_stock"]]


def stock_valuation(db: Session, shop_id: UUID) -> dict:
    batches = db.scalars(select(Batch).where(Batch.shop_id == shop_id, Batch.qty_remaining > 0)).all()
    product_ids = [b.product_id for b in batches]
    products = {
        p.id: p for p in db.scalars(select(Product).where(Product.id.in_(product_ids or [shop_id]))).all()
    }
    items = [
        {
            "batch_id": str(b.id),
            "product_id": str(b.product_id),
            "product_name": products[b.product_id].name if b.product_id in products else "",
            "qty_remaining": float(b.qty_remaining),
            "purchase_price": float(b.purchase_price),
            "value": float(money(b.qty_remaining * b.purchase_price)),
        }
        for b in batches
    ]
    total = money(sum((Decimal(str(i["value"])) for i in items), Decimal("0")))
    return {"items": items, "total_value": float(total)}


def batch_wise_sales(db: Session, shop_id: UUID, from_date: date | None, to_date: date | None) -> list[dict]:
    sales = _sales(db, shop_id, from_date, to_date)
    sale_ids = [s.id for s in sales]
    if not sale_ids:
        return []
    items = db.scalars(select(SaleItem).where(SaleItem.sale_id.in_(sale_ids))).all()
    items_by_id = {i.id: i for i in items}
    item_ids = [i.id for i in items]
    allocs = db.scalars(select(SaleAllocation).where(SaleAllocation.sale_item_id.in_(item_ids))).all()
    product_ids = [items_by_id[a.sale_item_id].product_id for a in allocs if a.sale_item_id in items_by_id]
    products = {
        p.id: p for p in db.scalars(select(Product).where(Product.id.in_(product_ids or [shop_id]))).all()
    }
    return [
        {
            "batch_id": str(a.batch_id),
            "sale_item_id": str(a.sale_item_id),
            "product_id": str(items_by_id[a.sale_item_id].product_id) if a.sale_item_id in items_by_id else None,
            "product_name": (
                products[items_by_id[a.sale_item_id].product_id].name
                if a.sale_item_id in items_by_id and items_by_id[a.sale_item_id].product_id in products
                else ""
            ),
            "qty": float(a.qty),
            "rate": float(a.rate),
            "revenue": float(money(a.qty * a.rate)),
            "purchase_price_at_sale": float(a.purchase_price_at_sale),
            "profit": float(money(a.qty * (a.rate - a.purchase_price_at_sale))),
        }
        for a in allocs
    ]
