from decimal import Decimal
from datetime import date

import pytest
from pydantic import ValidationError

from app.models import PaymentMode
from app.schemas import SaleIn


def test_sale_amounts_are_decimal():
    data = SaleIn(
        sale_date=date.today(),
        items=[{"product_id": "00000000-0000-0000-0000-000000000001", "qty": "2"}],
        paid_amount="20.50",
        payment_mode=PaymentMode.CASH,
    )
    assert data.paid_amount == Decimal("20.50")


def test_sale_requires_items():
    with pytest.raises(ValidationError):
        SaleIn(
            sale_date=date.today(),
            items=[],
            paid_amount="0",
            payment_mode=PaymentMode.CASH,
        )
