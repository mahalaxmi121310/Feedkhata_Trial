from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import INSUFFICIENT_STOCK, AppError
from app.core.money import money, qty
from app.models import Batch


@dataclass
class AllocationPlan:
    batch_id: UUID
    qty: Decimal
    rate: Decimal
    purchase_price_at_sale: Decimal
    batch: Batch


def allocate(
    db: Session,
    *,
    shop_id: UUID,
    product_id: UUID,
    qty_needed: Decimal,
    override_rate: Decimal | None = None,
    commit_deduction: bool = True,
    item_index: int | None = None,
) -> list[AllocationPlan]:
    needed = qty(qty_needed)
    batches = (
        db.execute(
            select(Batch)
            .where(
                Batch.shop_id == shop_id,
                Batch.product_id == product_id,
                Batch.qty_remaining > 0,
            )
            .order_by(Batch.purchase_date.asc(), Batch.created_at.asc(), Batch.id.asc())
            .with_for_update()
        )
        .scalars()
        .all()
    )
    available = sum((b.qty_remaining for b in batches), Decimal("0"))
    if available < needed:
        field = f"items[{item_index}].qty" if item_index is not None else "qty"
        raise AppError(
            INSUFFICIENT_STOCK,
            f"Only {available} available for product {product_id}",
            status_code=409,
            details=[{"field": field, "available": float(available), "product_id": str(product_id)}],
        )

    remaining = needed
    plans: list[AllocationPlan] = []
    for batch in batches:
        take = qty(min(batch.qty_remaining, remaining))
        rate = money(override_rate if override_rate is not None else batch.selling_price)
        plans.append(
            AllocationPlan(
                batch_id=batch.id,
                qty=take,
                rate=rate,
                purchase_price_at_sale=money(batch.purchase_price),
                batch=batch,
            )
        )
        if commit_deduction:
            batch.qty_remaining = qty(batch.qty_remaining - take)
        remaining = qty(remaining - take)
        if remaining == 0:
            break
    return plans


def product_stock_summary(db: Session, shop_id: UUID, product_id: UUID) -> dict:
    batches = (
        db.execute(
            select(Batch)
            .where(
                Batch.shop_id == shop_id,
                Batch.product_id == product_id,
                Batch.qty_remaining > 0,
            )
            .order_by(Batch.purchase_date.asc(), Batch.created_at.asc(), Batch.id.asc())
        )
        .scalars()
        .all()
    )
    total = qty(sum((b.qty_remaining for b in batches), Decimal("0")))
    current = money(batches[0].selling_price) if batches else None
    next_price = None
    next_after = None
    if batches:
        first = batches[0]
        for b in batches[1:]:
            if money(b.selling_price) != money(first.selling_price):
                next_price = money(b.selling_price)
                next_after = qty(first.qty_remaining)
                break
    return {
        "total_stock": total,
        "current_selling_price": current,
        "next_price": next_price,
        "next_price_after_qty": next_after,
    }
