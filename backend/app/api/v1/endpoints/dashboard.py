from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.envelope import ok
from app.db.session import get_db
from app.dependencies import get_current_user
from app.models import User
from app.services import dashboard as dashboard_service

router = APIRouter()


@router.get("")
def get_dashboard(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(dashboard_service.dashboard(db, user.shop_id))
