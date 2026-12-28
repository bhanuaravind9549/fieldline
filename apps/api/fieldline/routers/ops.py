from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from fieldline.db import get_db
from fieldline.deps import get_current_user
from fieldline.models import AuditEvent, Inventory, Job, Location, OutboxMessage, PurchaseOrder, Sku, Ticket, User
from fieldline.serialize import audit_dict, inventory_dict, job_dict, order_dict, outbox_dict, ticket_dict

router = APIRouter(prefix="/v1", tags=["ops"])


@router.get("/orders")
def orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(PurchaseOrder).order_by(PurchaseOrder.created_at.desc())).all()
    return [order_dict(row) for row in rows]


@router.get("/jobs")
def jobs(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(Job).order_by(Job.created_at.desc())).all()
    return [job_dict(row) for row in rows]


@router.get("/inventory")
def inventory(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(Inventory)
        .join(Location, Inventory.location_id == Location.id)
        .join(Sku, Inventory.sku_id == Sku.id)
        .order_by(Location.code, Sku.program, Sku.sku)
    ).all()
    return [inventory_dict(row) for row in rows]


@router.get("/tickets")
def tickets(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(Ticket).order_by(Ticket.created_at.desc())).all()
    return [ticket_dict(row) for row in rows]


@router.get("/outbox")
def outbox(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(OutboxMessage).order_by(OutboxMessage.created_at.desc())).all()
    return [outbox_dict(row) for row in rows]


@router.get("/audit")
def audit_log(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(200)).all()
    return [audit_dict(row) for row in rows]
