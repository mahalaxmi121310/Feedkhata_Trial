from typing import Any


class AppError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        details: list[dict[str, Any]] | None = None,
    ):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or []
        super().__init__(message)


VALIDATION_ERROR = "VALIDATION_ERROR"
UNAUTHORIZED = "UNAUTHORIZED"
FORBIDDEN = "FORBIDDEN"
NOT_FOUND = "NOT_FOUND"
CONFLICT = "CONFLICT"
INSUFFICIENT_STOCK = "INSUFFICIENT_STOCK"
BATCH_ALREADY_SOLD = "BATCH_ALREADY_SOLD"
CREDIT_REQUIRES_CUSTOMER = "CREDIT_REQUIRES_CUSTOMER"
PAYMENT_EXCEEDS_DUE = "PAYMENT_EXCEEDS_DUE"
CANNOT_DELETE_NONZERO_BALANCE = "CANNOT_DELETE_NONZERO_BALANCE"
DUPLICATE_REQUEST = "DUPLICATE_REQUEST"
INTERNAL_ERROR = "INTERNAL_ERROR"
