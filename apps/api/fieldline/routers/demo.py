from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from fieldline.db import Base, get_db
from fieldline.deps import get_current_user
from fieldline.models import User
from fieldline.seed import seed

router = APIRouter(prefix="/v1/demo", tags=["demo"])


@router.post("/reset")
def reset_demo(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(table.delete())
    db.commit()
    seed(db, date.today())
    return {"ok": True}
