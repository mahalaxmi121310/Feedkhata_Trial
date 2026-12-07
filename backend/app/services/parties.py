from datetime import datetime, timezone
from decimal import Decimal  # noqa: F401 used in ledger balance
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import CANNOT_DELETE_NONZERO_BALANCE, NOT_FOUND, AppError
from app.core.money import money
from app.models import Customer, LedgerEntry, PartyType, Purchase, Sale, Supplier
from app.schemas import CustomerIn, SupplierIn


def _customer_dict(c: Customer) -> dict:
    return {
        "id": str(c.id),
        "name": c.name,
        "phone": c.phone,
        "village": c.village,
        "address": c.address,
        "notes": c.notes,
        "due_amount": float(c.due_amount),
    }


def _supplier_dict(s: Supplier) -> dict:
    return {
        "id": str(s.id),
        "name": s.name,
        "phone": s.phone,
        "village": s.village,
        "address": s.address,
        "notes": s.notes,
        "payable_amount": float(s.payable_amount),
    }


def create_customer(db: Session, user, payload: CustomerIn) -> dict:
    row = Customer(
        shop_id=user.shop_id,
        name=payload.name,
        phone=payload.phone,
        village=payload.village,
        address=payload.address,
        notes=payload.notes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _customer_dict(row)


def list_customers(
    db: Session, shop_id: UUID, *, search: str | None, has_due: bool | None, page: int, limit: int
) -> tuple[list[dict], int]:
    q = select(Customer).where(Customer.shop_id == shop_id, Customer.deleted_at.is_(None))
    if search:
        q = q.where(Customer.name.ilike(f"%{search}%"))
    if has_due:
        q = q.where(Customer.due_amount > 0)
    rows = db.scalars(q.order_by(Customer.name)).all()
    total = len(rows)
    return [_customer_dict(c) for c in rows[(page - 1) * limit : page * limit]], total


def get_customer(db: Session, shop_id: UUID, customer_id: UUID) -> dict:
    row = db.scalar(
        select(Customer).where(
            Customer.id == customer_id, Customer.shop_id == shop_id, Customer.deleted_at.is_(None)
        )
    )
    if not row:
        raise AppError(NOT_FOUND, "Customer not found", status_code=404)
    return _customer_dict(row)


def update_customer(db: Session, user, customer_id: UUID, payload: CustomerIn) -> dict:
    row = db.scalar(
        select(Customer).where(
            Customer.id == customer_id, Customer.shop_id == user.shop_id, Customer.deleted_at.is_(None)
        )
    )
    if not row:
        raise AppError(NOT_FOUND, "Customer not found", status_code=404)
    row.name = payload.name
    row.phone = payload.phone
    row.village = payload.village
    row.address = payload.address
    row.notes = payload.notes
    db.commit()
    return _customer_dict(row)


def delete_customer(db: Session, user, customer_id: UUID) -> dict:
    row = db.scalar(
        select(Customer).where(
            Customer.id == customer_id, Customer.shop_id == user.shop_id, Customer.deleted_at.is_(None)
        )
    )
    if not row:
        raise AppError(NOT_FOUND, "Customer not found", status_code=404)
    if money(row.due_amount) != money(0):
        raise AppError(CANNOT_DELETE_NONZERO_BALANCE, "Customer has outstanding due", status_code=400)
    row.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": str(row.id), "deleted": True}


def party_ledger(db: Session, shop_id: UUID, party_type: PartyType, party_id: UUID) -> list[dict]:
    rows = db.scalars(
        select(LedgerEntry)
        .where(
            LedgerEntry.shop_id == shop_id,
            LedgerEntry.party_type == party_type,
            LedgerEntry.party_id == party_id,
        )
        .order_by(LedgerEntry.entry_date.asc(), LedgerEntry.created_at.asc())
    ).all()
    balance = Decimal("0")
    out = []
    for e in rows:
        if party_type == PartyType.CUSTOMER:
            balance = money(balance + e.debit - e.credit)
        else:
            balance = money(balance + e.credit - e.debit)
        reference = e.note or f"{e.reference_type}:{e.reference_id}"
        out.append(
            {
                "id": str(e.id),
                "entry_type": e.entry_type.value,
                "reference_type": e.reference_type,
                "reference_id": str(e.reference_id),
                "reference": reference,
                "debit": float(e.debit),
                "credit": float(e.credit),
                "entry_date": e.entry_date.isoformat(),
                "note": e.note,
                "running_balance": float(balance),
            }
        )
    return out


def customer_sales(db: Session, shop_id: UUID, customer_id: UUID) -> list[dict]:
    get_customer(db, shop_id, customer_id)
    rows = db.scalars(
        select(Sale)
        .where(Sale.shop_id == shop_id, Sale.customer_id == customer_id, Sale.deleted_at.is_(None))
        .order_by(Sale.sale_date.desc())
    ).all()
    return [
        {
            "id": str(s.id),
            "invoice_no": s.invoice_no,
            "sale_date": s.sale_date.isoformat(),
            "total_amount": float(s.total_amount),
            "due_amount": float(s.due_amount),
            "payment_mode": s.payment_mode.value,
        }
        for s in rows
    ]


def create_supplier(db: Session, user, payload: SupplierIn) -> dict:
    row = Supplier(
        shop_id=user.shop_id,
        name=payload.name,
        phone=payload.phone,
        village=payload.village,
        address=payload.address,
        notes=payload.notes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _supplier_dict(row)


def list_suppliers(
    db: Session, shop_id: UUID, *, search: str | None, has_due: bool | None, page: int, limit: int
) -> tuple[list[dict], int]:
    q = select(Supplier).where(Supplier.shop_id == shop_id, Supplier.deleted_at.is_(None))
    if search:
        q = q.where(Supplier.name.ilike(f"%{search}%"))
    if has_due:
        q = q.where(Supplier.payable_amount > 0)
    rows = db.scalars(q.order_by(Supplier.name)).all()
    total = len(rows)
    return [_supplier_dict(s) for s in rows[(page - 1) * limit : page * limit]], total


def get_supplier(db: Session, shop_id: UUID, supplier_id: UUID) -> dict:
    row = db.scalar(
        select(Supplier).where(
            Supplier.id == supplier_id, Supplier.shop_id == shop_id, Supplier.deleted_at.is_(None)
        )
    )
    if not row:
        raise AppError(NOT_FOUND, "Supplier not found", status_code=404)
    return _supplier_dict(row)


def update_supplier(db: Session, user, supplier_id: UUID, payload: SupplierIn) -> dict:
    row = db.scalar(
        select(Supplier).where(
            Supplier.id == supplier_id, Supplier.shop_id == user.shop_id, Supplier.deleted_at.is_(None)
        )
    )
    if not row:
        raise AppError(NOT_FOUND, "Supplier not found", status_code=404)
    row.name = payload.name
    row.phone = payload.phone
    row.village = payload.village
    row.address = payload.address
    row.notes = payload.notes
    db.commit()
    return _supplier_dict(row)


def delete_supplier(db: Session, user, supplier_id: UUID) -> dict:
    row = db.scalar(
        select(Supplier).where(
            Supplier.id == supplier_id, Supplier.shop_id == user.shop_id, Supplier.deleted_at.is_(None)
        )
    )
    if not row:
        raise AppError(NOT_FOUND, "Supplier not found", status_code=404)
    if money(row.payable_amount) != money(0):
        raise AppError(CANNOT_DELETE_NONZERO_BALANCE, "Supplier has outstanding payable", status_code=400)
    row.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": str(row.id), "deleted": True}


def supplier_purchases(db: Session, shop_id: UUID, supplier_id: UUID) -> list[dict]:
    get_supplier(db, shop_id, supplier_id)
    rows = db.scalars(
        select(Purchase)
        .where(
            Purchase.shop_id == shop_id,
            Purchase.supplier_id == supplier_id,
            Purchase.deleted_at.is_(None),
        )
        .order_by(Purchase.purchase_date.desc())
    ).all()
    return [
        {
            "id": str(p.id),
            "invoice_no": p.invoice_no,
            "purchase_date": p.purchase_date.isoformat(),
            "total_amount": float(p.total_amount),
            "due_amount": float(p.due_amount),
            "payment_mode": p.payment_mode.value,
        }
        for p in rows
    ]
