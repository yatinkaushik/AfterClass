from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Campus
from app.schemas import CampusOut

router = APIRouter(prefix="/campuses", tags=["campuses"])


@router.get("", response_model=list[CampusOut])
def list_campuses(db: Session = Depends(get_db)) -> list[Campus]:
    return db.query(Campus).filter(Campus.is_active == True).order_by(Campus.id.asc()).all()  # noqa: E712
