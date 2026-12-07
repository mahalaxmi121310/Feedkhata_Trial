import json
from typing import Any

from sqlalchemy.orm import Session

from app.models import IdempotencyKey


def get_cached_response(db: Session, shop_id, key: str) -> IdempotencyKey | None:
    return (
        db.query(IdempotencyKey)
        .filter(IdempotencyKey.shop_id == shop_id, IdempotencyKey.key == key)
        .first()
    )


def store_response(
    db: Session,
    *,
    shop_id,
    key: str,
    method: str,
    path: str,
    status_code: int,
    body: Any,
) -> None:
    row = IdempotencyKey(
        shop_id=shop_id,
        key=key,
        method=method,
        path=path,
        response_status=status_code,
        response_body=json.dumps(body, default=str),
    )
    db.add(row)
    db.commit()
