from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import BATCH_ALREADY_SOLD, NOT_FOUND, VALIDATION_ERROR, AppError
from app.core.money import money, qty
from app.models import (
    Batch,
    BookDirection,
    CashBookEntry,
    LedgerEntry,
    LedgerEntryType,
    PartyType,
    Payment,
    PaymentMode,
    Product,
    Purchase,
    PurchaseItem,
    Shop,
    Supplier,
)
from app.schemas import PurchaseIn


def _next_purchase_invoice(db: Session, shop: Shop) -> str:
    seq = shop.next_purchase_seq
    shop.next_purchase_seq = seq + 1
    return f"P-{seq:06d}"


def create_purchase(db: Session, user, payload: PurchaseIn) -> dict:
    shop = db.get(Shop, user.shop_id)
    if not shop:
        raise AppError(NOT_FOUND, "Shop not found", status_code=404)

    supplier = db.scalar(
        select(Supplier).where(
            Supplier.id == payload.supplier_id,
            Supplier.shop_id == user.shop_id,
            Supplier.deleted_at.is_(None),
        )
    )
    if not supplier:
        raise AppError(NOT_FOUND, "Supplier not found", status_code=404)

    items_data = []
    total = Decimal("0.00")
    for line in payload.items:
        product = db.scalar(
            select(Product).where(
                Product.id == line.product_id,
                Product.shop_id == user.shop_id,
                Product.deleted_at.is_(None),
            )
        )
        if not product:
            raise AppError(NOT_FOUND, f"Product {line.product_id} not found", status_code=404)
        line_total = money(qty(line.qty) * money(line.purchase_price))
        total = money(total + line_total)
        items_data.append((product, line, line_total))

    paid = money(payload.paid_amount)
    if payload.payment_mode == PaymentMode.CREDIT and paid != Decimal("0.00"):
        raise AppError(VALIDATION_ERROR, "Credit purchase paid_amount must be 0", status_code=400)
    if paid > total:
        raise AppError(VALIDATION_ERROR, "paid_amount cannot exceed total", status_code=400)
    due = money(total - paid)

    purchase = Purchase(
        shop_id=user.shop_id,
        invoice_no=_next_purchase_invoice(db, shop),
        supplier_id=supplier.id,
        purchase_date=payload.purchase_date,
        total_amount=total,
        payment_mode=payload.payment_mode,
        paid_amount=paid,
        due_amount=due,
        note=payload.note,
    )
    db.add(purchase)
    db.flush()

    batches_out = []
    for product, line, line_total in items_data:
        item = PurchaseItem(
            purchase_id=purchase.id,
            product_id=product.id,
            qty=qty(line.qty),
            purchase_price=money(line.purchase_price),
            selling_price=money(line.selling_price),
            line_total=line_total,
        )
        db.add(item)
        db.flush()
        batch = Batch(
            shop_id=user.shop_id,
            product_id=product.id,
            purchase_id=purchase.id,
            purchase_item_id=item.id,
            supplier_id=supplier.id,
            qty_purchased=qty(line.qty),
            qty_remaining=qty(line.qty),
            purchase_price=money(line.purchase_price),
            selling_price=money(line.selling_price),
            purchase_date=payload.purchase_date,
        )
        db.add(batch)
        db.flush()
        batches_out.append(batch)

    if due > 0:
        supplier.payable_amount = money(supplier.payable_amount + due)
        db.add(
            LedgerEntry(
                shop_id=user.shop_id,
                party_type=PartyType.SUPPLIER,
                party_id=supplier.id,
                entry_type=LedgerEntryType.PURCHASE,
                reference_type="purchase",
                reference_id=purchase.id,
                debit=money(0),
                credit=due,
                entry_date=payload.purchase_date,
                note="Purchase due",
            )
        )

    if paid > 0 and payload.payment_mode in (PaymentMode.CASH, PaymentMode.UPI):
        db.add(
            Payment(
                shop_id=user.shop_id,
                party_type=PartyType.SUPPLIER,
                party_id=supplier.id,
                amount=paid,
                mode=payload.payment_mode,
                payment_date=payload.purchase_date,
                note="Purchase payment",
            )
        )
        db.add(
            CashBookEntry(
                shop_id=user.shop_id,
                mode=payload.payment_mode,
                direction=BookDirection.OUT,
                amount=paid,
                source_type="purchase",
                source_id=purchase.id,
                entry_date=payload.purchase_date,
            )
        )

    db.commit()
    return get_purchase(db, user.shop_id, purchase.id)


def get_purchase(db: Session, shop_id: UUID, purchase_id: UUID) -> dict:
    purchase = db.scalar(
        select(Purchase)
        .options(joinedload(Purchase.items), joinedload(Purchase.batches))
        .where(Purchase.id == purchase_id, Purchase.shop_id == shop_id, Purchase.deleted_at.is_(None))
    )
    if not purchase:
        raise AppError(NOT_FOUND, "Purchase not found", status_code=404)
    supplier = db.get(Supplier, purchase.supplier_id)
    products = {
        p.id: p
        for p in db.scalars(
            select(Product).where(Product.id.in_([i.product_id for i in purchase.items] or [shop_id]))
        ).all()
    }
    return {
        "id": str(purchase.id),
        "invoice_no": purchase.invoice_no,
        "supplier_id": str(purchase.supplier_id),
        "supplier_name": supplier.name if supplier else "",
        "purchase_date": purchase.purchase_date.isoformat(),
        "total_amount": float(purchase.total_amount),
        "payment_mode": purchase.payment_mode.value,
        "paid_amount": float(purchase.paid_amount),
        "due_amount": float(purchase.due_amount),
        "note": purchase.note,
        "items": [
            {
                "id": str(i.id),
                "product_id": str(i.product_id),
                "product_name": products[i.product_id].name if i.product_id in products else "",
                "qty": float(i.qty),
                "purchase_price": float(i.purchase_price),
                "selling_price": float(i.selling_price),
                "line_total": float(i.line_total),
            }
            for i in purchase.items
        ],
        "batches": [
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
            for b in purchase.batches
        ],
    }


def _assert_untouched(db: Session, purchase: Purchase) -> None:
    batches = db.scalars(select(Batch).where(Batch.purchase_id == purchase.id)).all()
    for b in batches:
        if b.qty_remaining != b.qty_purchased:
            raise AppError(
                BATCH_ALREADY_SOLD,
                "Purchase cannot be changed because batch stock was already sold or adjusted",
                status_code=409,
            )


def update_purchase(db: Session, user, purchase_id: UUID, payload: PurchaseIn) -> dict:
    purchase = db.scalar(
        select(Purchase).where(
            Purchase.id == purchase_id, Purchase.shop_id == user.shop_id, Purchase.deleted_at.is_(None)
        )
    )
    if not purchase:
        raise AppError(NOT_FOUND, "Purchase not found", status_code=404)
    _assert_untouched(db, purchase)
    delete_purchase(db, user, purchase_id, soft_only_check=False)
    return create_purchase(db, user, payload)


def delete_purchase(db: Session, user, purchase_id: UUID, soft_only_check: bool = True) -> dict:
    purchase = db.scalar(
        select(Purchase)
        .options(joinedload(Purchase.batches))
        .where(Purchase.id == purchase_id, Purchase.shop_id == user.shop_id, Purchase.deleted_at.is_(None))
    )
    if not purchase:
        raise AppError(NOT_FOUND, "Purchase not found", status_code=404)
    _assert_untouched(db, purchase)

    supplier = db.get(Supplier, purchase.supplier_id)
    if purchase.due_amount > 0 and supplier:
        supplier.payable_amount = money(supplier.payable_amount - purchase.due_amount)
        db.add(
            LedgerEntry(
                shop_id=user.shop_id,
                party_type=PartyType.SUPPLIER,
                party_id=supplier.id,
                entry_type=LedgerEntryType.REVERSAL,
                reference_type="purchase",
                reference_id=purchase.id,
                debit=purchase.due_amount,
                credit=money(0),
                entry_date=purchase.purchase_date,
                note="Purchase delete reversal",
            )
        )

    if purchase.paid_amount > 0 and purchase.payment_mode in (PaymentMode.CASH, PaymentMode.UPI):
        db.add(
            CashBookEntry(
                shop_id=user.shop_id,
                mode=purchase.payment_mode,
                direction=BookDirection.IN,
                amount=purchase.paid_amount,
                source_type="purchase_void",
                source_id=purchase.id,
                entry_date=purchase.purchase_date,
            )
        )

    for batch in list(purchase.batches):
        db.delete(batch)

    purchase.deleted_at = datetime.now(timezone.utc)
    purchase.deleted_by = user.id
    db.commit()
    return {"id": str(purchase.id), "deleted": True}


def list_purchases(
    db: Session,
    shop_id: UUID,
    *,
    page: int,
    limit: int,
    from_date,
    to_date,
    supplier_id: UUID | None,
    payment_mode: PaymentMode | None,
) -> tuple[list[dict], int]:
    q = select(Purchase).where(Purchase.shop_id == shop_id, Purchase.deleted_at.is_(None))
    if from_date:
        q = q.where(Purchase.purchase_date >= from_date)
    if to_date:
        q = q.where(Purchase.purchase_date <= to_date)
    if supplier_id:
        q = q.where(Purchase.supplier_id == supplier_id)
    if payment_mode:
        q = q.where(Purchase.payment_mode == payment_mode)
    rows_all = db.scalars(q.order_by(Purchase.purchase_date.desc(), Purchase.created_at.desc())).all()
    total = len(rows_all)
    rows = rows_all[(page - 1) * limit : page * limit]
    supplier_ids = [p.supplier_id for p in rows]
    suppliers = {
        s.id: s
        for s in db.scalars(select(Supplier).where(Supplier.id.in_(supplier_ids or [shop_id]))).all()
    }
    return [
        {
            "id": str(p.id),
            "invoice_no": p.invoice_no,
            "supplier_id": str(p.supplier_id),
            "supplier_name": suppliers[p.supplier_id].name if p.supplier_id in suppliers else "",
            "purchase_date": p.purchase_date.isoformat(),
            "total_amount": float(p.total_amount),
            "payment_mode": p.payment_mode.value,
            "paid_amount": float(p.paid_amount),
            "due_amount": float(p.due_amount),
        }
        for p in rows
    ], total
