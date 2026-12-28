import logging
from datetime import date, timedelta

from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from fieldline.config import get_settings
from fieldline.db import Base
from fieldline.models import (  # noqa: F401 — register metadata before reset
    AuditEvent,
    CalendarDay,
    Case,
    Inventory,
    Job,
    Location,
    OutboxMessage,
    Promo,
    PurchaseOrder,
    SalesDay,
    Sku,
    Ticket,
    User,
)
from fieldline.simulate import ITEMS, PROMO_CODE, PROMO_SKU, STORES, build_history, promo_windows

logger = logging.getLogger("fieldline.seed")

NETWORK = "seven_eleven"


def ensure_schema(engine) -> None:
    tables = set(inspect(engine).get_table_names())
    if tables and ("sales_days" not in tables or "assets" in tables):
        logger.info("schema.reset reason=outdated_tables")
        with engine.begin() as conn:
            for name in ("assets", *[t.name for t in reversed(Base.metadata.sorted_tables)]):
                if name in tables:
                    conn.exec_driver_sql(f'DROP TABLE IF EXISTS "{name}"')
    Base.metadata.create_all(bind=engine)


def seed_if_empty(db: Session, today: date | None = None) -> bool:
    """Seeds an empty tenant, or re-seeds when the date has rolled past the seeded history."""
    today = today or date.today()
    empty = db.scalar(select(User).limit(1)) is None
    latest = db.scalar(select(func.max(CalendarDay.day)))
    if not empty and latest == today + timedelta(days=1):
        return False
    logger.info("seed.reset empty=%s latest_calendar=%s", empty, latest)
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(table.delete())
    db.commit()
    seed(db, today)
    return True


def seed(db: Session, today: date) -> None:
    db.add(
        User(
            id="user-maya",
            email="maya.chen@worldlink-us.com",
            name="Maya Chen",
            title="Multi-store franchise operator",
            password=get_settings().demo_password,
        )
    )

    locations: dict[str, Location] = {}
    for store in STORES:
        location = Location(
            id=f"loc-{store.code}",
            network=NETWORK,
            code=store.code,
            name=store.name,
            kind=store.kind,
            franchisee=store.franchisee,
            manager_email=store.manager_email,
            profile=store.profile,
        )
        locations[store.code] = location
    db.add_all(locations.values())

    skus: dict[str, Sku] = {}
    for item in ITEMS:
        skus[item.sku] = Sku(
            id=f"sku-{item.sku}",
            network=NETWORK,
            sku=item.sku,
            name=item.name,
            category=item.category,
            program=item.program,
            price_cents=item.price_cents,
            unit_cost=item.unit_cost,
            shelf_life_days=item.shelf_life_days,
            min_display=item.min_display,
            markdown_pct=item.markdown_pct,
            daypart_mix=item.daypart_mix,
            launched_on=today - timedelta(days=item.launched_days_ago) if item.launched_days_ago else None,
        )
    db.add_all(skus.values())
    db.flush()

    history = build_history(today)
    db.add_all(
        CalendarDay(
            location_id=locations[row.store].id,
            day=row.day,
            high_f=row.high_f,
            rain=row.rain,
            event=row.event,
        )
        for row in history.calendar
    )
    db.add_all(
        SalesDay(
            location_id=locations[row.store].id,
            sku_id=skus[row.sku].id,
            day=row.day,
            ordered=row.ordered,
            sold=row.sold,
            wasted=row.wasted,
            stocked_out=row.stocked_out,
            demand=row.demand,
        )
        for row in history.sales
    )
    db.add_all(
        Inventory(
            location_id=locations[row.store].id,
            sku_id=skus[row.sku].id,
            on_hand=row.on_hand,
            expiring_today=row.expiring_today,
            inbound=0,
        )
        for row in history.inventory
    )
    for index, (start, end) in enumerate(promo_windows(today)):
        db.add(
            Promo(
                network=NETWORK,
                code=PROMO_CODE if end > today else f"{PROMO_CODE}-{index + 1}",
                sku=PROMO_SKU,
                name="Big Bite 2 for $3",
                starts_on=start,
                ends_on=end,
                status="active" if end > today else "ended",
            )
        )
    db.commit()
    logger.info("seed.done stores=%d skus=%d sales_rows=%d", len(locations), len(skus), len(history.sales))
