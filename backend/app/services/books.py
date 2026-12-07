from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import money
from app.models import (
    BookDirection,
    CashBookEntry,
    Customer,
    PartyType,
    Payment,
    PaymentMode,
    Purchase,
    Sale,
    Shop,
    Supplier,
)


def _normalize_source_type(source_type: str) -> str:
    if source_type in ("customer_payment", "supplier_payment"):
        return "payment"
    return source_type


def _party_name_for_entry(db: Session, shop_id: UUID, source_type: str, source_id: UUID) -> str | None:
    if source_type in ("sale", "sale_void"):
        sale = db.scalar(select(Sale).where(Sale.id == source_id, Sale.shop_id == shop_id))
        if not sale:
            return None
        if not sale.customer_id:
            return "Walk-in"
        customer = db.get(Customer, sale.customer_id)
        return customer.name if customer else None
    if source_type in ("purchase", "purchase_void"):
        purchase = db.scalar(select(Purchase).where(Purchase.id == source_id, Purchase.shop_id == shop_id))
        if not purchase:
            return None
        supplier = db.get(Supplier, purchase.supplier_id)
        return supplier.name if supplier else None
    if source_type in ("customer_payment", "supplier_payment", "payment"):
        payment = db.scalar(select(Payment).where(Payment.id == source_id, Payment.shop_id == shop_id))
        if not payment:
            return None
        if payment.party_type == PartyType.CUSTOMER:
            customer = db.get(Customer, payment.party_id)
            return customer.name if customer else None
        supplier = db.get(Supplier, payment.party_id)
        return supplier.name if supplier else None
    return None


def _reference_for_entry(db: Session, shop_id: UUID, source_type: str, source_id: UUID) -> str | None:
    if source_type in ("sale", "sale_void"):
        sale = db.scalar(select(Sale).where(Sale.id == source_id, Sale.shop_id == shop_id))
        return sale.invoice_no if sale else None
    if source_type in ("purchase", "purchase_void"):
        purchase = db.scalar(select(Purchase).where(Purchase.id == source_id, Purchase.shop_id == shop_id))
        return purchase.invoice_no if purchase else None
    if source_type in ("customer_payment", "supplier_payment", "payment"):
        return "Payment"
    return None


def book_entries(
    db: Session,
    shop_id: UUID,
    mode: PaymentMode,
    *,
    from_date: date | None,
    to_date: date | None,
) -> dict:
    shop = db.get(Shop, shop_id)
    opening = money(shop.opening_cash if mode == PaymentMode.CASH else shop.opening_upi)
    q = select(CashBookEntry).where(CashBookEntry.shop_id == shop_id, CashBookEntry.mode == mode)
    if from_date:
        q = q.where(CashBookEntry.entry_date >= from_date)
    if to_date:
        q = q.where(CashBookEntry.entry_date <= to_date)
    rows = db.scalars(q.order_by(CashBookEntry.entry_date.asc(), CashBookEntry.created_at.asc())).all()

    # Prior balance before from_date
    prior = Decimal("0")
    if from_date:
        prior_rows = db.scalars(
            select(CashBookEntry).where(
                CashBookEntry.shop_id == shop_id,
                CashBookEntry.mode == mode,
                CashBookEntry.entry_date < from_date,
            )
        ).all()
        for r in prior_rows:
            prior = money(prior + (r.amount if r.direction == BookDirection.IN else -r.amount))

    opening_balance = money(opening + prior)
    running = opening_balance
    total_in = Decimal("0")
    total_out = Decimal("0")
    entries = []
    for r in rows:
        delta = r.amount if r.direction == BookDirection.IN else -r.amount
        running = money(running + delta)
        if r.direction == BookDirection.IN:
            total_in = money(total_in + r.amount)
        else:
            total_out = money(total_out + r.amount)
        entries.append(
            {
                "id": str(r.id),
                "direction": r.direction.value,
                "amount": float(r.amount),
                "source_type": _normalize_source_type(r.source_type),
                "source_id": str(r.source_id),
                "entry_date": r.entry_date.isoformat(),
                "balance": float(running),
                "party_name": _party_name_for_entry(db, shop_id, r.source_type, r.source_id),
                "reference": _reference_for_entry(db, shop_id, r.source_type, r.source_id),
            }
        )
    return {
        "mode": mode.value,
        "opening_balance": float(opening_balance),
        "closing_balance": float(running),
        "total_in": float(total_in),
        "total_out": float(total_out),
        "entries": entries,
    }


def credit_ledger(db: Session, shop_id: UUID) -> list[dict]:
    customers = db.scalars(
        select(Customer)
        .where(Customer.shop_id == shop_id, Customer.deleted_at.is_(None), Customer.due_amount > 0)
        .order_by(Customer.due_amount.desc())
    ).all()
    suppliers = db.scalars(
        select(Supplier)
        .where(Supplier.shop_id == shop_id, Supplier.deleted_at.is_(None), Supplier.payable_amount > 0)
        .order_by(Supplier.payable_amount.desc())
    ).all()
    rows = [
        {
            "id": str(c.id),
            "name": c.name,
            "phone": c.phone,
            "village": c.village,
            "party_type": PartyType.CUSTOMER.value,
            "due_amount": float(c.due_amount),
        }
        for c in customers
    ]
    rows.extend(
        {
            "id": str(s.id),
            "name": s.name,
            "phone": s.phone,
            "village": s.village,
            "party_type": PartyType.SUPPLIER.value,
            "due_amount": float(s.payable_amount),
        }
        for s in suppliers
    )
    rows.sort(key=lambda r: r["due_amount"], reverse=True)
    return rows
