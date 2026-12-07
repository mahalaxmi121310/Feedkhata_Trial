from decimal import Decimal
from uuid import uuid4

import pytest

from app.core.errors import AppError
from app.services.books import _normalize_source_type
from app.services.fifo import allocate


def test_normalize_payment_source_types():
    assert _normalize_source_type("customer_payment") == "payment"
    assert _normalize_source_type("supplier_payment") == "payment"
    assert _normalize_source_type("sale") == "sale"


def test_insufficient_stock_field_uses_item_index(monkeypatch):
    class FakeSession:
        def execute(self, *_args, **_kwargs):
            class Result:
                def scalars(self):
                    return self

                def all(self):
                    return []

            return Result()

    with pytest.raises(AppError) as exc:
        allocate(
            FakeSession(),
            shop_id=uuid4(),
            product_id=uuid4(),
            qty_needed=Decimal("1"),
            commit_deduction=False,
            item_index=0,
        )
    assert exc.value.code == "INSUFFICIENT_STOCK"
    assert exc.value.details[0]["field"] == "items[0].qty"
