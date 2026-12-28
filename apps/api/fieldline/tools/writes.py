from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from fieldline.models import (
    AuditEvent,
    Inventory,
    Job,
    OutboxMessage,
    PurchaseOrder,
    Sku,
    Ticket,
    utcnow,
)


class WriteError(RuntimeError):
    pass


def _next_number(db: Session, model, prefix: str, start: int = 1000) -> str:
    count = db.scalar(select(func.count()).select_from(model)) or 0
    return f"{prefix}-{start + count + 1}"


def audit(db: Session, *, actor: str, action: str, payload: dict, case_id: str | None = None) -> None:
    db.add(AuditEvent(actor=actor, action=action, payload=payload, case_id=case_id))


def _inventory_row(db: Session, location_id: str, sku: str) -> Inventory:
    row = db.scalar(
        select(Inventory)
        .join(Sku, Inventory.sku_id == Sku.id)
        .where(Inventory.location_id == location_id, Sku.sku == sku)
    )
    if row is None:
        raise WriteError(f"No inventory record for item {sku} at this store.")
    return row


def submit_fresh_order(
    db: Session,
    *,
    network: str,
    case_id: str,
    location_id: str,
    supplier: str,
    delivery_date: date,
    lines: list[dict],
) -> PurchaseOrder:
    ordered = [line for line in lines if int(line["qty"]) > 0]
    if not ordered:
        raise WriteError("Order has no lines with a quantity above zero.")
    for line in ordered:
        _inventory_row(db, location_id, line["sku"]).inbound += int(line["qty"])
    po = PurchaseOrder(
        number=_next_number(db, PurchaseOrder, "PO", 48000),
        network=network,
        case_id=case_id,
        location_id=location_id,
        supplier=supplier,
        delivery_date=delivery_date,
        status="submitted",
        lines=ordered,
        total_units=sum(int(line["qty"]) for line in ordered),
        total_cost_cents=sum(int(line["qty"]) * int(line["unit_cost"]) for line in ordered),
        created_at=utcnow(),
    )
    db.add(po)
    db.flush()
    return po


def _create_job(
    db: Session,
    *,
    network: str,
    case_id: str,
    location_id: str,
    kind: str,
    title: str,
    due: str,
    steps: list[dict],
) -> Job:
    job = Job(
        number=_next_number(db, Job, "TSK"),
        network=network,
        case_id=case_id,
        location_id=location_id,
        kind=kind,
        status="scheduled",
        due=due,
        title=title,
        steps=steps,
        created_at=utcnow(),
    )
    db.add(job)
    db.flush()
    return job


def publish_cook_plan(
    db: Session, *, network: str, case_id: str, location_id: str, title: str, due: str, steps: list[dict]
) -> Job:
    if not steps:
        raise WriteError("Cook plan has no batches.")
    return _create_job(
        db, network=network, case_id=case_id, location_id=location_id, kind="cook_plan", title=title, due=due, steps=steps
    )


def schedule_markdown(
    db: Session, *, network: str, case_id: str, location_id: str, sku: str, name: str, units: int, pct: int, at: str
) -> Job:
    row = _inventory_row(db, location_id, sku)
    if units > row.expiring_today:
        raise WriteError(f"Only {row.expiring_today} units of {name} expire today; cannot mark down {units}.")
    return _create_job(
        db,
        network=network,
        case_id=case_id,
        location_id=location_id,
        kind="markdown",
        title=f"Mark down {units} × {name} {pct}% at {at}",
        due=f"Today {at}",
        steps=[{"time": at, "sku": sku, "name": name, "units": units, "note": f"{pct}% off, day-of-expiry label"}],
    )


def create_ticket(
    db: Session, *, network: str, case_id: str, title: str, body: str, severity: str = "medium"
) -> Ticket:
    ticket = Ticket(
        number=_next_number(db, Ticket, "EXC"),
        network=network,
        case_id=case_id,
        severity=severity,
        title=title,
        body=body,
        status="open",
        created_at=utcnow(),
    )
    db.add(ticket)
    db.flush()
    return ticket


def send_notice(
    db: Session, *, network: str, case_id: str, recipient: str, subject: str, body: str, channel: str = "email"
) -> OutboxMessage:
    message = OutboxMessage(
        network=network,
        case_id=case_id,
        channel=channel,
        recipient=recipient,
        subject=subject,
        body=body,
        status="sent",
        created_at=utcnow(),
    )
    db.add(message)
    db.flush()
    return message


def execute_proposal(
    db: Session,
    *,
    network: str,
    case_id: str,
    actor: str,
    writes: list[dict],
    location_id: str,
) -> dict:
    created: dict[str, list] = {"orders": [], "tasks": [], "tickets": [], "outbox": [], "inventory": []}
    for item in writes:
        tool = item["tool"]
        payload = item.get("payload") or {}
        if tool == "submit_fresh_order":
            po = submit_fresh_order(
                db,
                network=network,
                case_id=case_id,
                location_id=location_id,
                supplier=payload["supplier"],
                delivery_date=date.fromisoformat(payload["delivery_date"]),
                lines=payload["lines"],
            )
            created["orders"].append(
                {"number": po.number, "units": po.total_units, "cost_usd": round(po.total_cost_cents / 100, 2)}
            )
            for line in po.lines:
                row = _inventory_row(db, location_id, line["sku"])
                created["inventory"].append(
                    {"sku": line["sku"], "name": line["name"], "on_hand": row.on_hand, "inbound": row.inbound}
                )
        elif tool == "publish_cook_plan":
            job = publish_cook_plan(
                db,
                network=network,
                case_id=case_id,
                location_id=location_id,
                title=payload["title"],
                due=payload["due"],
                steps=payload["steps"],
            )
            created["tasks"].append({"number": job.number, "title": job.title})
        elif tool == "schedule_markdown":
            job = schedule_markdown(
                db,
                network=network,
                case_id=case_id,
                location_id=location_id,
                sku=payload["sku"],
                name=payload["name"],
                units=int(payload["units"]),
                pct=int(payload["pct"]),
                at=payload["at"],
            )
            created["tasks"].append({"number": job.number, "title": job.title})
        elif tool == "create_ticket":
            ticket = create_ticket(
                db,
                network=network,
                case_id=case_id,
                title=payload["title"],
                body=payload["body"],
                severity=payload.get("severity") or "medium",
            )
            created["tickets"].append({"number": ticket.number, "title": ticket.title})
        elif tool == "send_notice":
            notice = send_notice(
                db,
                network=network,
                case_id=case_id,
                recipient=payload["recipient"],
                subject=payload["subject"],
                body=payload["body"],
            )
            created["outbox"].append({"recipient": notice.recipient, "subject": notice.subject})
        else:
            raise WriteError(f"Unknown write tool: {tool}")

        audit(db, actor=actor, action=f"write.{tool}", payload={"summary": item.get("summary", tool)}, case_id=case_id)

    return created
