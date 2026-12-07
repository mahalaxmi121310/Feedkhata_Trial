from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models.entities import PaymentMode


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshIn(BaseModel):
    refresh_token: str


class MeOut(BaseModel):
    id: UUID
    name: str
    email: EmailStr
    phone: str | None = None
    role: str
    shop_id: UUID
    shop_name: str


class CustomerIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=20)
    village: str | None = Field(default=None, max_length=120)
    address: str | None = None
    notes: str | None = None


class CustomerOut(ORMModel):
    id: UUID
    name: str
    phone: str | None
    village: str | None
    address: str | None
    notes: str | None
    due_amount: Decimal


class SupplierIn(CustomerIn):
    pass


class SupplierOut(ORMModel):
    id: UUID
    name: str
    phone: str | None
    village: str | None
    address: str | None
    notes: str | None
    payable_amount: Decimal


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    brand: str | None = None
    unit: str = Field(default="bag", pattern="^(bag|kg)$")
    low_stock_limit: Decimal = Field(default=Decimal("0"), ge=0)


class ProductStatusIn(BaseModel):
    is_active: bool


class ProductOut(BaseModel):
    id: UUID
    name: str
    brand: str | None
    unit: str
    low_stock_limit: Decimal
    is_active: bool
    total_stock: Decimal
    current_selling_price: Decimal | None = None
    next_price: Decimal | None = None
    next_price_after_qty: Decimal | None = None
    is_low_stock: bool = False


class BatchOut(ORMModel):
    id: UUID
    product_id: UUID
    supplier_id: UUID
    purchase_id: UUID
    qty_purchased: Decimal
    qty_remaining: Decimal
    purchase_price: Decimal
    selling_price: Decimal
    purchase_date: date


class SaleItemIn(BaseModel):
    product_id: UUID
    qty: Decimal = Field(gt=0)
    override_rate: Decimal | None = Field(default=None, ge=0)


class SaleIn(BaseModel):
    customer_id: UUID | None = None
    sale_date: date
    items: list[SaleItemIn] = Field(min_length=1)
    discount: Decimal = Field(default=Decimal("0"), ge=0)
    payment_mode: PaymentMode
    paid_amount: Decimal = Field(ge=0)
    note: str | None = Field(default=None, max_length=500)


class AllocationOut(BaseModel):
    batch_id: UUID
    qty: Decimal
    rate: Decimal
    purchase_price_at_sale: Decimal


class SaleItemOut(BaseModel):
    product_id: UUID
    product_name: str
    qty: Decimal
    rate_overridden: bool
    override_rate: Decimal | None
    line_total: Decimal
    allocations: list[AllocationOut]


class SaleOut(BaseModel):
    id: UUID
    invoice_no: str
    customer: dict | None
    sale_date: date
    items: list[SaleItemOut]
    subtotal: Decimal
    discount: Decimal
    total_amount: Decimal
    payment_mode: PaymentMode
    paid_amount: Decimal
    due_amount: Decimal
    profit: Decimal
    note: str | None = None
    voided: bool = False


class PurchaseItemIn(BaseModel):
    product_id: UUID
    qty: Decimal = Field(gt=0)
    purchase_price: Decimal = Field(ge=0)
    selling_price: Decimal = Field(ge=0)


class PurchaseIn(BaseModel):
    supplier_id: UUID
    purchase_date: date
    items: list[PurchaseItemIn] = Field(min_length=1)
    payment_mode: PaymentMode = PaymentMode.CREDIT
    paid_amount: Decimal = Field(default=Decimal("0"), ge=0)
    note: str | None = Field(default=None, max_length=500)


class PurchaseItemOut(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    qty: Decimal
    purchase_price: Decimal
    selling_price: Decimal
    line_total: Decimal


class PurchaseOut(BaseModel):
    id: UUID
    invoice_no: str
    supplier_id: UUID
    supplier_name: str
    purchase_date: date
    total_amount: Decimal
    payment_mode: PaymentMode
    paid_amount: Decimal
    due_amount: Decimal
    note: str | None
    items: list[PurchaseItemOut]
    batches: list[BatchOut]


class PartyPaymentIn(BaseModel):
    amount: Decimal = Field(gt=0)
    mode: PaymentMode
    payment_date: date
    note: str | None = Field(default=None, max_length=500)

    @field_validator("mode")
    @classmethod
    def cash_or_upi(cls, value: PaymentMode) -> PaymentMode:
        if value == PaymentMode.CREDIT:
            raise ValueError("Payment mode must be cash or upi")
        return value


class StockAdjustmentIn(BaseModel):
    batch_id: UUID
    qty_change: Decimal
    reason: str = Field(min_length=1, max_length=255)
    adjustment_date: date

    @model_validator(mode="after")
    def nonzero(self):
        if self.qty_change == 0:
            raise ValueError("qty_change cannot be zero")
        return self


class SettingsOut(ORMModel):
    name: str
    owner_name: str | None
    phone: str | None
    opening_cash: Decimal
    opening_upi: Decimal
    language: str


class SettingsIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    owner_name: str | None = None
    phone: str | None = None
    opening_cash: Decimal | None = Field(default=None, ge=0)
    opening_upi: Decimal | None = Field(default=None, ge=0)
    language: str | None = Field(default=None, max_length=20)


class LedgerEntryOut(BaseModel):
    id: UUID
    entry_type: str
    reference_type: str
    reference_id: UUID
    reference: str | None = None
    debit: Decimal
    credit: Decimal
    entry_date: date
    note: str | None
    running_balance: Decimal


class DashboardOut(BaseModel):
    today_sales: Decimal
    total_dues: Decimal
    low_stock_count: int
    cash_balance: Decimal
    upi_balance: Decimal
    month_profit: Decimal
    stock_value: Decimal
    recent_transactions: list[dict]
    low_stock_products: list[ProductOut]
