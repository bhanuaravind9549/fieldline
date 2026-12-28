import logging
import time
from datetime import date, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from fieldline.agents.graph import invoke_order
from fieldline.agents.runtime import OverrideError, apply_overrides
from fieldline.db import get_db
from fieldline.deps import get_current_user
from fieldline.models import Case, Location, User, utcnow
from fieldline.schemas import ApproveRequest, CaseCreate
from fieldline.seed import seed_if_empty
from fieldline.serialize import case_dict
from fieldline.tools.writes import WriteError, audit, execute_proposal

logger = logging.getLogger("fieldline.cases")
router = APIRouter(prefix="/v1/cases", tags=["cases"])


def _next_case_number(db: Session) -> str:
    count = db.scalar(select(func.count()).select_from(Case)) or 0
    return f"ORD-{2400 + count + 1}"


def _get_case(db: Session, case_id: str) -> Case:
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Order review not found")
    return case


@router.get("")
def list_cases(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(Case).order_by(Case.created_at.desc())).all()
    return [case_dict(row, full=False) for row in rows]


@router.post("")
def create_case(payload: CaseCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    seed_if_empty(db)
    location = db.scalar(select(Location).where(Location.code == payload.store_code))
    if location is None:
        raise HTTPException(status_code=404, detail=f"Store {payload.store_code} not found")
    for_date = payload.for_date or date.today() + timedelta(days=1)
    existing = db.scalar(
        select(Case).where(Case.location_id == location.id, Case.for_date == for_date).order_by(Case.created_at.desc())
    )
    if existing:
        return case_dict(existing)

    case = Case(
        number=_next_case_number(db),
        network=payload.network,
        status="draft",
        title=f"Fresh order · store {location.code} · {for_date.strftime('%a %b %d').replace(' 0', ' ')}",
        for_date=for_date,
        location_id=location.id,
        actor_id=user.id,
        trace=[],
    )
    db.add(case)
    db.flush()
    audit(db, actor=user.email, action="order.created", payload={"number": case.number, "store": location.code}, case_id=case.id)
    db.commit()
    db.refresh(case)
    return case_dict(case)


@router.get("/{case_id}")
def get_case(case_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return case_dict(_get_case(db, case_id))


@router.post("/{case_id}/run")
def run_case(case_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    case = _get_case(db, case_id)
    if case.status in {"submitted", "executing"}:
        raise HTTPException(status_code=409, detail="This order was already submitted")

    correlation_id = str(uuid4())
    started = time.perf_counter()
    logger.info("order.run.start case=%s store=%s correlation=%s", case.number, case.location.code, correlation_id)
    result = invoke_order(db, location=case.location, for_date=case.for_date)
    proposal = result["proposal"]
    case.trace = result["trace"]
    case.proposal = proposal
    case.correlation_id = correlation_id
    case.status = "needs_review" if proposal.get("needs_human") else "awaiting_approval"
    case.updated_at = utcnow()
    audit(
        db,
        actor=user.email,
        action="order.drafted",
        payload={
            "correlation_id": correlation_id,
            "status": case.status,
            "order_units": proposal["totals"]["order_units"],
            "critic": proposal.get("critic_status"),
        },
        case_id=case.id,
    )
    db.commit()
    db.refresh(case)
    logger.info(
        "order.run.done case=%s correlation=%s status=%s ms=%d",
        case.number,
        correlation_id,
        case.status,
        (time.perf_counter() - started) * 1000,
    )
    return case_dict(case)


@router.post("/{case_id}/approve")
def approve_case(
    case_id: str,
    payload: ApproveRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    payload = payload or ApproveRequest()
    case = _get_case(db, case_id)
    if case.status != "awaiting_approval":
        raise HTTPException(status_code=409, detail="Nothing is pending approval on this order")
    proposal = case.proposal or {}
    try:
        writes, changes = apply_overrides(proposal, payload.quantities)
    except OverrideError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not writes:
        raise HTTPException(status_code=409, detail="The critic suppressed all writes on this order")

    case_number = case.number
    try:
        for change in changes:
            audit(db, actor=user.email, action="order.override", payload=change, case_id=case.id)
        created = execute_proposal(
            db,
            network=case.network,
            case_id=case.id,
            actor=user.email,
            writes=writes,
            location_id=case.location_id,
        )
        created["overrides"] = changes
        case.status = "submitted"
        case.execution = created
        case.updated_at = utcnow()
        audit(
            db,
            actor=user.email,
            action="order.approved",
            payload={"orders": created["orders"], "overrides": len(changes), "note": payload.note},
            case_id=case.id,
        )
        db.commit()
    except WriteError as exc:
        db.rollback()
        logger.warning("order.approve.rolled_back case=%s reason=%s", case_number, exc)
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.refresh(case)
    logger.info("order.approve.done case=%s correlation=%s overrides=%d", case.number, case.correlation_id, len(changes))
    return case_dict(case)
