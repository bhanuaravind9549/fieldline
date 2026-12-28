from fieldline.models import AuditEvent, Case, Inventory, Job, OutboxMessage, PurchaseOrder, Ticket
from fieldline.tools.reads import store_dict


def case_dict(case: Case, *, full: bool = True) -> dict:
    proposal = case.proposal or {}
    payload = {
        "id": case.id,
        "number": case.number,
        "network": case.network,
        "status": case.status,
        "title": case.title,
        "for_date": case.for_date.isoformat(),
        "store": store_dict(case.location),
        "correlation_id": case.correlation_id,
        "actor": case.actor.name,
        "totals": proposal.get("totals"),
        "impact_usd": (proposal.get("impact") or {}).get("amount_usd"),
        "created_at": case.created_at,
        "updated_at": case.updated_at,
    }
    if full:
        payload.update({"trace": case.trace or [], "proposal": case.proposal, "execution": case.execution})
    return payload


def order_dict(po: PurchaseOrder) -> dict:
    return {
        "id": po.id,
        "number": po.number,
        "case_id": po.case_id,
        "store_code": po.location.code,
        "store_name": po.location.name,
        "supplier": po.supplier,
        "delivery_date": po.delivery_date.isoformat(),
        "status": po.status,
        "lines": po.lines,
        "total_units": po.total_units,
        "total_cost_usd": round(po.total_cost_cents / 100, 2),
        "created_at": po.created_at,
    }


def job_dict(job: Job) -> dict:
    return {
        "id": job.id,
        "number": job.number,
        "case_id": job.case_id,
        "store_code": job.location.code,
        "kind": job.kind,
        "status": job.status,
        "due": job.due,
        "title": job.title,
        "steps": job.steps,
        "created_at": job.created_at,
    }


def inventory_dict(row: Inventory) -> dict:
    return {
        "store_code": row.location.code,
        "store_name": row.location.name,
        "sku": row.sku.sku,
        "name": row.sku.name,
        "program": row.sku.program,
        "on_hand": row.on_hand,
        "expiring_today": row.expiring_today,
        "inbound": row.inbound,
        "shelf_life_days": row.sku.shelf_life_days,
    }


def ticket_dict(ticket: Ticket) -> dict:
    return {
        "id": ticket.id,
        "number": ticket.number,
        "case_id": ticket.case_id,
        "severity": ticket.severity,
        "title": ticket.title,
        "body": ticket.body,
        "status": ticket.status,
        "created_at": ticket.created_at,
    }


def outbox_dict(row: OutboxMessage) -> dict:
    return {
        "id": row.id,
        "case_id": row.case_id,
        "channel": row.channel,
        "recipient": row.recipient,
        "subject": row.subject,
        "body": row.body,
        "status": row.status,
        "created_at": row.created_at,
    }


def audit_dict(row: AuditEvent) -> dict:
    return {
        "id": row.id,
        "case_id": row.case_id,
        "actor": row.actor,
        "action": row.action,
        "payload": row.payload,
        "created_at": row.created_at,
    }
