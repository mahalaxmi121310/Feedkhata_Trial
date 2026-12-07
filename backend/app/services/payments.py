from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NOT_FOUND, PAYMENT_EXCEEDS_DUE, AppError
from app.core.money import money
from app.models import (
    BookDirection,
    CashBookEntry,
    Customer,
    LedgerEntry,
    LedgerEntryType,
    PartyType,
    Payment,
    PaymentMode,
    Supplier,
)
from app.schemas import PartyPaymentIn


def receive_customer_payment(db: Session, user, customer_id: UUID, payload: PartyPaymentIn) -> dict:
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.shop_id == user.shop_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not customer:
        raise AppError(NOT_FOUND, "Customer not found", status_code=404)
    amount = money(payload.amount)
    if amount > money(customer.due_amount):
        raise AppError(PAYMENT_EXCEEDS_DUE, "Amount exceeds customer due", status_code=400)

    customer.due_amount = money(customer.due_amount - amount)
    payment = Payment(
        shop_id=user.shop_id,
        party_type=PartyType.CUSTOMER,
        party_id=customer.id,
        amount=amount,
        mode=payload.mode,
        payment_date=payload.payment_date,
        note=payload.note,
    )
    db.add(payment)
    db.flush()
    db.add(
        LedgerEntry(
            shop_id=user.shop_id,
            party_type=PartyType.CUSTOMER,
            party_id=customer.id,
            entry_type=LedgerEntryType.PAYMENT,
            reference_type="payment",
            reference_id=payment.id,
            debit=money(0),
            credit=amount,
            entry_date=payload.payment_date,
            note=payload.note,
        )
    )
    if payload.mode in (PaymentMode.CASH, PaymentMode.UPI):
        db.add(
            CashBookEntry(
                shop_id=user.shop_id,
                mode=payload.mode,
                direction=BookDirection.IN,
                amount=amount,
                source_type="customer_payment",
                source_id=payment.id,
                entry_date=payload.payment_date,
            )
        )
    db.commit()
    return {
        "id": str(payment.id),
        "amount": float(amount),
        "mode": payload.mode.value,
        "payment_date": payload.payment_date.isoformat(),
        "note": payload.note,
        "customer_due": float(customer.due_amount),
    }


def pay_supplier(db: Session, user, supplier_id: UUID, payload: PartyPaymentIn) -> dict:
    supplier = db.scalar(
        select(Supplier).where(
            Supplier.id == supplier_id,
            Supplier.shop_id == user.shop_id,
            Supplier.deleted_at.is_(None),
        )
    )
    if not supplier:
        raise AppError(NOT_FOUND, "Supplier not found", status_code=404)
    amount = money(payload.amount)
    if amount > money(supplier.payable_amount):
        raise AppError(PAYMENT_EXCEEDS_DUE, "Amount exceeds supplier payable", status_code=400)

    supplier.payable_amount = money(supplier.payable_amount - amount)
    payment = Payment(
        shop_id=user.shop_id,
        party_type=PartyType.SUPPLIER,
        party_id=supplier.id,
        amount=amount,
        mode=payload.mode,
        payment_date=payload.payment_date,
        note=payload.note,
    )
    db.add(payment)
    db.flush()
    db.add(
        LedgerEntry(
            shop_id=user.shop_id,
            party_type=PartyType.SUPPLIER,
            party_id=supplier.id,
            entry_type=LedgerEntryType.PAYMENT,
            reference_type="payment",
            reference_id=payment.id,
            debit=amount,
            credit=money(0),
            entry_date=payload.payment_date,
            note=payload.note,
        )
    )
    if payload.mode in (PaymentMode.CASH, PaymentMode.UPI):
        db.add(
            CashBookEntry(
                shop_id=user.shop_id,
                mode=payload.mode,
                direction=BookDirection.OUT,
                amount=amount,
                source_type="supplier_payment",
                source_id=payment.id,
                entry_date=payload.payment_date,
            )
        )
    db.commit()
    return {
        "id": str(payment.id),
        "amount": float(amount),
        "mode": payload.mode.value,
        "payment_date": payload.payment_date.isoformat(),
        "note": payload.note,
        "supplier_payable": float(supplier.payable_amount),
    }
