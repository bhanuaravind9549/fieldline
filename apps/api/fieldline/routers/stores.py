from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from fieldline.db import get_db
from fieldline.deps import get_current_user
from fieldline.models import Case, Location, User
from fieldline.seed import seed_if_empty
from fieldline.serialize import case_dict
from fieldline.tools.reads import calendar_for, store_actuals, store_backtest, store_dict, waste_anomalies

router = APIRouter(prefix="/v1/stores", tags=["stores"])


def _summary(db: Session, location: Location) -> dict:
    tomorrow = date.today() + timedelta(days=1)
    backtest = store_backtest(db, location)
    actuals = store_actuals(db, location.id)
    cal = calendar_for(db, location.id, tomorrow)
    latest = db.scalar(
        select(Case)
        .where(Case.location_id == location.id, Case.for_date == tomorrow)
        .order_by(Case.created_at.desc())
    )
    return {
        **store_dict(location),
        "tomorrow": {
            "date": tomorrow.isoformat(),
            "high_f": cal.high_f if cal else None,
            "rain": cal.rain if cal else None,
            "event": cal.event if cal else None,
        },
        "last_28_days": actuals,
        "backtest": {k: v for k, v in backtest.items() if k not in {"per_sku", "daily"}},
        "anomalies": waste_anomalies(db, location.id),
        "order": case_dict(latest, full=False) if latest else None,
    }


@router.get("")
def list_stores(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    seed_if_empty(db)
    locations = db.scalars(select(Location).order_by(Location.code)).all()
    return [_summary(db, location) for location in locations]


@router.get("/{code}")
def get_store_detail(code: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    location = db.scalar(select(Location).where(Location.code == code))
    if location is None:
        raise HTTPException(status_code=404, detail="Store not found")
    return {**_summary(db, location), "backtest_detail": store_backtest(db, location)}
