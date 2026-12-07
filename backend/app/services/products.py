from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NOT_FOUND, VALIDATION_ERROR, AppError
from app.core.money import money, qty
from app.models import Batch, Product, Purchase, PurchaseItem, Sale, SaleAllocation, SaleItem, StockAdjustment
from app.schemas import ProductIn, StockAdjustmentIn
from app.services.fifo import product_stock_summary


def serialize_product(db: Session, product: Product) -> dict:
    summary = product_stock_summary(db, product.shop_id, product.id)
    total = summary["total_stock"]
    return {
        "id": str(product.id),
        "name": product.name,
        "brand": product.brand,
        "unit": product.unit,
        "low_stock_limit": float(product.low_stock_limit),
        "is_active": product.is_active,
        "total_stock": float(total),
        "current_selling_price": float(summary["current_selling_price"])
        if summary["current_selling_price"] is not None
        else None,
        "next_price": float(summary["next_price"]) if summary["next_price"] is not None else None,
        "next_price_after_qty": float(summary["next_price_after_qty"])
        if summary["next_price_after_qty"] is not None
        else None,
        "is_low_stock": total <= product.low_stock_limit,
    }


def create_product(db: Session, user, payload: ProductIn) -> dict:
    product = Product(
        shop_id=user.shop_id,
        name=payload.name,
        brand=payload.brand,
        unit=payload.unit,
        low_stock_limit=qty(payload.low_stock_limit),
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return serialize_product(db, product)


def list_products(db: Session, shop_id: UUID, *, search: str | None, page: int, limit: int) -> tuple[list[dict], int]:
    q = select(Product).where(Product.shop_id == shop_id, Product.deleted_at.is_(None))
    if search:
        q = q.where(Product.name.ilike(f"%{search}%"))
    rows = db.scalars(q.order_by(Product.name)).all()
    total = len(rows)
    page_rows = rows[(page - 1) * limit : page * limit]
    return [serialize_product(db, p) for p in page_rows], total


def get_product(db: Session, shop_id: UUID, product_id: UUID) -> dict:
    product = db.scalar(
        select(Product).where(Product.id == product_id, Product.shop_id == shop_id, Product.deleted_at.is_(None))
    )
    if not product:
        raise AppError(NOT_FOUND, "Product not found", status_code=404)
    return serialize_product(db, product)


def update_product(db: Session, user, product_id: UUID, payload: ProductIn) -> dict:
    product = db.scalar(
        select(Product).where(
            Product.id == product_id, Product.shop_id == user.shop_id, Product.deleted_at.is_(None)
        )
    )
    if not product:
        raise AppError(NOT_FOUND, "Product not found", status_code=404)
    product.name = payload.name
    product.brand = payload.brand
    product.unit = payload.unit
    product.low_stock_limit = qty(payload.low_stock_limit)
    db.commit()
    return serialize_product(db, product)


def set_product_status(db: Session, user, product_id: UUID, is_active: bool) -> dict:
    product = db.scalar(
        select(Product).where(
            Product.id == product_id, Product.shop_id == user.shop_id, Product.deleted_at.is_(None)
        )
    )
    if not product:
        raise AppError(NOT_FOUND, "Product not found", status_code=404)
    product.is_active = is_active
    db.commit()
    return serialize_product(db, product)


def list_batches(db: Session, shop_id: UUID, product_id: UUID, *, active: bool | None) -> list[dict]:
    get_product(db, shop_id, product_id)
    q = select(Batch).where(Batch.shop_id == shop_id, Batch.product_id == product_id)
    if active:
        q = q.where(Batch.qty_remaining > 0)
    rows = db.scalars(q.order_by(Batch.purchase_date.asc(), Batch.created_at.asc())).all()
    return [
        {
            "id": str(b.id),
            "product_id": str(b.product_id),
            "supplier_id": str(b.supplier_id),
            "purchase_id": str(b.purchase_id),
            "qty_purchased": float(b.qty_purchased),
            "qty_remaining": float(b.qty_remaining),
            "purchase_price": float(b.purchase_price),
            "selling_price": float(b.selling_price),
            "purchase_date": b.purchase_date.isoformat(),
        }
        for b in rows
    ]


def stock_history(db: Session, shop_id: UUID, product_id: UUID) -> list[dict]:
    get_product(db, shop_id, product_id)
    events: list[dict] = []
    purchases = db.scalars(
        select(PurchaseItem)
        .join(Purchase)
        .where(
            PurchaseItem.product_id == product_id,
            Purchase.shop_id == shop_id,
            Purchase.deleted_at.is_(None),
        )
    ).all()
    for item in purchases:
        events.append(
            {
                "id": str(item.id),
                "type": "purchase_in",
                "qty": float(item.qty),
                "date": item.purchase.purchase_date.isoformat() if item.purchase else None,
                "reference_id": str(item.purchase_id),
            }
        )
    allocations = db.scalars(
        select(SaleAllocation)
        .join(SaleItem)
        .join(Sale)
        .where(
            SaleItem.product_id == product_id,
            Sale.shop_id == shop_id,
            Sale.deleted_at.is_(None),
        )
    ).all()
    for alloc in allocations:
        events.append(
            {
                "id": str(alloc.id),
                "type": "sale_out",
                "qty": float(-alloc.qty),
                "date": alloc.sale_item.sale.sale_date.isoformat() if alloc.sale_item and alloc.sale_item.sale else None,
                "reference_id": str(alloc.sale_item.sale_id),
            }
        )
    adjustments = db.scalars(
        select(StockAdjustment)
        .join(Batch)
        .where(StockAdjustment.shop_id == shop_id, Batch.product_id == product_id)
    ).all()
    for adj in adjustments:
        events.append(
            {
                "id": str(adj.id),
                "type": "adjustment",
                "qty": float(adj.qty_change),
                "date": adj.adjustment_date.isoformat(),
                "reference_id": str(adj.id),
                "reason": adj.reason,
            }
        )
    events.sort(key=lambda e: e.get("date") or "")
    return events


def create_adjustment(db: Session, user, payload: StockAdjustmentIn) -> dict:
    batch = db.scalar(
        select(Batch).where(Batch.id == payload.batch_id, Batch.shop_id == user.shop_id).with_for_update()
    )
    if not batch:
        raise AppError(NOT_FOUND, "Batch not found", status_code=404)
    change = qty(payload.qty_change)
    new_qty = qty(batch.qty_remaining + change)
    if new_qty < 0:
        raise AppError(VALIDATION_ERROR, "Adjustment would make remaining quantity negative", status_code=400)
    if new_qty > batch.qty_purchased:
        raise AppError(
            VALIDATION_ERROR,
            "Positive adjustment cannot exceed purchased quantity",
            status_code=400,
        )
    batch.qty_remaining = new_qty
    adj = StockAdjustment(
        shop_id=user.shop_id,
        batch_id=batch.id,
        qty_change=change,
        reason=payload.reason,
        adjustment_date=payload.adjustment_date,
    )
    db.add(adj)
    db.commit()
    db.refresh(adj)
    return {
        "id": str(adj.id),
        "batch_id": str(batch.id),
        "qty_change": float(change),
        "qty_remaining": float(batch.qty_remaining),
        "reason": adj.reason,
        "adjustment_date": adj.adjustment_date.isoformat(),
    }
