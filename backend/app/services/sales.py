from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import (
    CREDIT_REQUIRES_CUSTOMER,
    NOT_FOUND,
    VALIDATION_ERROR,
    AppError,
)
from app.core.money import money, qty
from app.models import (
    BookDirection,
    CashBookEntry,
    Customer,
    LedgerEntry,
    LedgerEntryType,
    PartyType,
    Payment,
    PaymentMode,
    Product,
    Sale,
    SaleAllocation,
    SaleItem,
    Shop,
)
from app.schemas import SaleIn
from app.services.fifo import allocate


def _next_invoice(db: Session, shop: Shop) -> str:
    seq = shop.next_invoice_seq
    shop.next_invoice_seq = seq + 1
    return f"S-{seq:06d}"


def _validate_payment(payload: SaleIn, total: Decimal) -> tuple[Decimal, Decimal]:
    paid = money(payload.paid_amount)
    total = money(total)
    if payload.payment_mode == PaymentMode.CREDIT:
        if payload.customer_id is None:
            raise AppError(CREDIT_REQUIRES_CUSTOMER, "Credit sale requires a customer", status_code=400)
        if paid != Decimal("0.00"):
            raise AppError(VALIDATION_ERROR, "Credit sale paid_amount must be 0", status_code=400)
        return money(0), total
    if paid > total:
        raise AppError(VALIDATION_ERROR, "paid_amount cannot exceed total", status_code=400)
    due = money(total - paid)
    if payload.customer_id is None and due > 0:
        raise AppError(
            CREDIT_REQUIRES_CUSTOMER,
            "Walk-in sale requires full cash/UPI payment",
            status_code=400,
        )
    if due > 0 and payload.customer_id is None:
        raise AppError(CREDIT_REQUIRES_CUSTOMER, "Partial payment requires a customer", status_code=400)
    return paid, due


def preview_or_create_sale(
    db: Session,
    user,
    payload: SaleIn,
    *,
    persist: bool,
) -> dict:
    shop = db.get(Shop, user.shop_id)
    if not shop:
        raise AppError(NOT_FOUND, "Shop not found", status_code=404)

    customer = None
    if payload.customer_id:
        customer = db.scalar(
            select(Customer).where(
                Customer.id == payload.customer_id,
                Customer.shop_id == user.shop_id,
                Customer.deleted_at.is_(None),
            )
        )
        if not customer:
            raise AppError(NOT_FOUND, "Customer not found", status_code=404)

    item_rows = []
    subtotal = Decimal("0.00")
    profit = Decimal("0.00")

    for item_index, line in enumerate(payload.items):
        product = db.scalar(
            select(Product).where(
                Product.id == line.product_id,
                Product.shop_id == user.shop_id,
                Product.deleted_at.is_(None),
                Product.is_active.is_(True),
            )
        )
        if not product:
            raise AppError(NOT_FOUND, f"Product {line.product_id} not found", status_code=404)

        plans = allocate(
            db,
            shop_id=user.shop_id,
            product_id=product.id,
            qty_needed=line.qty,
            override_rate=line.override_rate,
            commit_deduction=persist,
            item_index=item_index,
        )
        line_total = money(sum((p.qty * p.rate for p in plans), Decimal("0")))
        line_profit = money(
            sum((p.qty * (p.rate - p.purchase_price_at_sale) for p in plans), Decimal("0"))
        )
        subtotal = money(subtotal + line_total)
        profit = money(profit + line_profit)
        item_rows.append(
            {
                "product": product,
                "qty": qty(line.qty),
                "override_rate": line.override_rate,
                "rate_overridden": line.override_rate is not None,
                "line_total": line_total,
                "plans": plans,
            }
        )

    discount = money(payload.discount)
    if discount > subtotal:
        raise AppError(VALIDATION_ERROR, "Discount cannot exceed subtotal", status_code=400)
    total = money(subtotal - discount)
    profit = money(profit - discount)
    paid, due = _validate_payment(payload, total)

    if not persist:
        return _sale_dict(
            sale_id=None,
            invoice_no="PREVIEW",
            customer=customer,
            sale_date=payload.sale_date,
            item_rows=item_rows,
            subtotal=subtotal,
            discount=discount,
            total=total,
            payment_mode=payload.payment_mode,
            paid=paid,
            due=due,
            profit=profit,
            note=payload.note,
        )

    sale = Sale(
        shop_id=user.shop_id,
        invoice_no=_next_invoice(db, shop),
        customer_id=customer.id if customer else None,
        sale_date=payload.sale_date,
        subtotal=subtotal,
        discount=discount,
        total_amount=total,
        payment_mode=payload.payment_mode,
        paid_amount=paid,
        due_amount=due,
        profit=profit,
        note=payload.note,
    )
    db.add(sale)
    db.flush()

    for row in item_rows:
        item = SaleItem(
            sale_id=sale.id,
            product_id=row["product"].id,
            qty=row["qty"],
            rate_overridden=row["rate_overridden"],
            override_rate=money(row["override_rate"]) if row["override_rate"] is not None else None,
            line_total=row["line_total"],
        )
        db.add(item)
        db.flush()
        for plan in row["plans"]:
            db.add(
                SaleAllocation(
                    sale_item_id=item.id,
                    batch_id=plan.batch_id,
                    qty=plan.qty,
                    rate=plan.rate,
                    purchase_price_at_sale=plan.purchase_price_at_sale,
                )
            )

    if due > 0 and customer:
        customer.due_amount = money(customer.due_amount + due)
        db.add(
            LedgerEntry(
                shop_id=user.shop_id,
                party_type=PartyType.CUSTOMER,
                party_id=customer.id,
                entry_type=LedgerEntryType.SALE,
                reference_type="sale",
                reference_id=sale.id,
                debit=due,
                credit=money(0),
                entry_date=payload.sale_date,
                note=f"Sale {sale.invoice_no}",
            )
        )

    if paid > 0 and payload.payment_mode in (PaymentMode.CASH, PaymentMode.UPI):
        db.add(
            Payment(
                shop_id=user.shop_id,
                party_type=PartyType.CUSTOMER,
                party_id=customer.id if customer else user.shop_id,
                amount=paid,
                mode=payload.payment_mode,
                payment_date=payload.sale_date,
                note=f"Sale {sale.invoice_no}",
            )
        )
        db.add(
            CashBookEntry(
                shop_id=user.shop_id,
                mode=payload.payment_mode,
                direction=BookDirection.IN,
                amount=paid,
                source_type="sale",
                source_id=sale.id,
                entry_date=payload.sale_date,
            )
        )

    db.commit()
    return get_sale(db, user.shop_id, sale.id)


def get_sale(db: Session, shop_id: UUID, sale_id: UUID) -> dict:
    sale = db.scalar(
        select(Sale)
        .options(joinedload(Sale.items).joinedload(SaleItem.allocations))
        .where(Sale.id == sale_id, Sale.shop_id == shop_id)
    )
    if not sale:
        raise AppError(NOT_FOUND, "Sale not found", status_code=404)
    customer = db.get(Customer, sale.customer_id) if sale.customer_id else None
    products = {
        p.id: p
        for p in db.scalars(
            select(Product).where(Product.id.in_([i.product_id for i in sale.items] or [shop_id]))
        ).all()
    }
    item_rows = []
    for item in sale.items:
        product = products.get(item.product_id)
        item_rows.append(
            {
                "product": product,
                "qty": item.qty,
                "override_rate": item.override_rate,
                "rate_overridden": item.rate_overridden,
                "line_total": item.line_total,
                "plans": [
                    type(
                        "P",
                        (),
                        {
                            "batch_id": a.batch_id,
                            "qty": a.qty,
                            "rate": a.rate,
                            "purchase_price_at_sale": a.purchase_price_at_sale,
                        },
                    )()
                    for a in item.allocations
                ],
            }
        )
    data = _sale_dict(
        sale_id=sale.id,
        invoice_no=sale.invoice_no,
        customer=customer,
        sale_date=sale.sale_date,
        item_rows=item_rows,
        subtotal=sale.subtotal,
        discount=sale.discount,
        total=sale.total_amount,
        payment_mode=sale.payment_mode,
        paid=sale.paid_amount,
        due=sale.due_amount,
        profit=sale.profit,
        note=sale.note,
    )
    data["voided"] = sale.deleted_at is not None
    return data


def _sale_dict(**kwargs) -> dict:
    customer = kwargs["customer"]
    return {
        "id": str(kwargs["sale_id"]) if kwargs["sale_id"] else None,
        "invoice_no": kwargs["invoice_no"],
        "customer": {"id": str(customer.id), "name": customer.name} if customer else None,
        "sale_date": kwargs["sale_date"].isoformat(),
        "items": [
            {
                "product_id": str(row["product"].id),
                "product_name": row["product"].name if row["product"] else "",
                "qty": float(row["qty"]),
                "rate_overridden": row["rate_overridden"],
                "override_rate": float(row["override_rate"]) if row["override_rate"] is not None else None,
                "line_total": float(row["line_total"]),
                "allocations": [
                    {
                        "batch_id": str(p.batch_id),
                        "qty": float(p.qty),
                        "rate": float(p.rate),
                        "purchase_price_at_sale": float(p.purchase_price_at_sale),
                    }
                    for p in row["plans"]
                ],
            }
            for row in kwargs["item_rows"]
        ],
        "subtotal": float(kwargs["subtotal"]),
        "discount": float(kwargs["discount"]),
        "total_amount": float(kwargs["total"]),
        "payment_mode": kwargs["payment_mode"].value
        if hasattr(kwargs["payment_mode"], "value")
        else kwargs["payment_mode"],
        "paid_amount": float(kwargs["paid"]),
        "due_amount": float(kwargs["due"]),
        "profit": float(kwargs["profit"]),
        "note": kwargs["note"],
    }


def void_sale(db: Session, user, sale_id: UUID) -> dict:
    sale = db.scalar(
        select(Sale)
        .options(joinedload(Sale.items).joinedload(SaleItem.allocations))
        .where(Sale.id == sale_id, Sale.shop_id == user.shop_id, Sale.deleted_at.is_(None))
    )
    if not sale:
        raise AppError(NOT_FOUND, "Sale not found", status_code=404)

    from app.models import Batch

    for item in sale.items:
        for alloc in item.allocations:
            batch = db.get(Batch, alloc.batch_id)
            if batch:
                batch.qty_remaining = qty(batch.qty_remaining + alloc.qty)

    if sale.due_amount > 0 and sale.customer_id:
        customer = db.get(Customer, sale.customer_id)
        if customer:
            customer.due_amount = money(customer.due_amount - sale.due_amount)
            db.add(
                LedgerEntry(
                    shop_id=user.shop_id,
                    party_type=PartyType.CUSTOMER,
                    party_id=customer.id,
                    entry_type=LedgerEntryType.REVERSAL,
                    reference_type="sale",
                    reference_id=sale.id,
                    debit=money(0),
                    credit=sale.due_amount,
                    entry_date=date.today(),
                    note=f"Void sale {sale.invoice_no}",
                )
            )

    if sale.paid_amount > 0 and sale.payment_mode in (PaymentMode.CASH, PaymentMode.UPI):
        db.add(
            CashBookEntry(
                shop_id=user.shop_id,
                mode=sale.payment_mode,
                direction=BookDirection.OUT,
                amount=sale.paid_amount,
                source_type="sale_void",
                source_id=sale.id,
                entry_date=date.today(),
            )
        )

    sale.deleted_at = datetime.now(timezone.utc)
    sale.deleted_by = user.id
    db.commit()
    return {"id": str(sale.id), "voided": True}


def list_sales(
    db: Session,
    shop_id: UUID,
    *,
    page: int,
    limit: int,
    from_date: date | None,
    to_date: date | None,
    payment_mode: PaymentMode | None,
    customer_id: UUID | None,
) -> tuple[list[dict], int, float]:
    q = select(Sale).where(Sale.shop_id == shop_id, Sale.deleted_at.is_(None))
    if from_date:
        q = q.where(Sale.sale_date >= from_date)
    if to_date:
        q = q.where(Sale.sale_date <= to_date)
    if payment_mode:
        q = q.where(Sale.payment_mode == payment_mode)
    if customer_id:
        q = q.where(Sale.customer_id == customer_id)
    all_rows = db.scalars(q).unique().all()
    total = len(all_rows)
    total_amount = float(money(sum((s.total_amount for s in all_rows), Decimal("0"))))
    rows = sorted(all_rows, key=lambda s: (s.sale_date, s.created_at), reverse=True)[
        (page - 1) * limit : page * limit
    ]
    customer_ids = [s.customer_id for s in rows if s.customer_id]
    customers = {
        c.id: c
        for c in db.scalars(select(Customer).where(Customer.id.in_(customer_ids or [shop_id]))).all()
    }
    return [
        {
            "id": str(s.id),
            "invoice_no": s.invoice_no,
            "sale_date": s.sale_date.isoformat(),
            "customer_id": str(s.customer_id) if s.customer_id else None,
            "customer_name": customers[s.customer_id].name if s.customer_id in customers else None,
            "total_amount": float(s.total_amount),
            "payment_mode": s.payment_mode.value,
            "paid_amount": float(s.paid_amount),
            "due_amount": float(s.due_amount),
            "profit": float(s.profit),
        }
        for s in rows
    ], total, total_amount
