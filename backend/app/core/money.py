from decimal import ROUND_HALF_UP, Decimal

MONEY_QUANT = Decimal("0.01")
QTY_QUANT = Decimal("0.001")


def money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def qty(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
