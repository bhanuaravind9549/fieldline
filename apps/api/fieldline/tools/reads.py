from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from fieldline.ml.forecast import DayContext, DemandModel, Forecast, Observation, backtest_sku
from fieldline.models import CalendarDay, Inventory, Location, Promo, SalesDay, Sku

BACKTEST_DAYS = 28
ANOMALY_WINDOW = 7
MIN_BASELINE_DAYS = 14

_BACKTEST_CACHE: dict[tuple[str, date], dict] = {}


def store_dict(location: Location) -> dict:
    return {
        "id": location.id,
        "code": location.code,
        "name": location.name,
        "kind": location.kind,
        "franchisee": location.franchisee,
        "manager_email": location.manager_email,
        "profile": location.profile,
    }


def get_store(db: Session, code: str) -> Location | None:
    return db.scalar(select(Location).where(Location.code == code))


def list_skus(db: Session) -> list[Sku]:
    return list(db.scalars(select(Sku).order_by(Sku.program, Sku.sku)).all())


def _promo_days(db: Session) -> dict[str, list[tuple[date, date]]]:
    windows: dict[str, list[tuple[date, date]]] = defaultdict(list)
    for promo in db.scalars(select(Promo)).all():
        windows[promo.sku].append((promo.starts_on, promo.ends_on))
    return windows


def active_promos(db: Session, day: date) -> list[Promo]:
    return list(db.scalars(select(Promo).where(Promo.starts_on <= day, Promo.ends_on >= day)).all())


def day_context(db: Session, location_id: str, day: date, sku: str, promos: dict | None = None) -> DayContext | None:
    cal = db.scalar(select(CalendarDay).where(CalendarDay.location_id == location_id, CalendarDay.day == day))
    if cal is None:
        return None
    windows = (promos if promos is not None else _promo_days(db)).get(sku, [])
    return DayContext(
        day=day,
        high_f=cal.high_f,
        rain=cal.rain,
        event=cal.event,
        promo=any(start <= day <= end for start, end in windows),
    )


def calendar_for(db: Session, location_id: str, day: date) -> CalendarDay | None:
    return db.scalar(select(CalendarDay).where(CalendarDay.location_id == location_id, CalendarDay.day == day))


def sales_history(db: Session, location_id: str) -> dict[str, list[tuple[Observation, int, int]]]:
    """Per SKU, oldest first: (observation, ordered_by_store, simulated_demand)."""
    calendar = {
        row.day: row
        for row in db.scalars(select(CalendarDay).where(CalendarDay.location_id == location_id)).all()
    }
    promos = _promo_days(db)
    rows = db.execute(
        select(SalesDay, Sku.sku)
        .join(Sku, SalesDay.sku_id == Sku.id)
        .where(SalesDay.location_id == location_id)
        .order_by(SalesDay.day)
    ).all()
    history: dict[str, list[tuple[Observation, int, int]]] = defaultdict(list)
    for sale, sku in rows:
        cal = calendar[sale.day]
        ctx = DayContext(
            day=sale.day,
            high_f=cal.high_f,
            rain=cal.rain,
            event=cal.event,
            promo=any(start <= sale.day <= end for start, end in promos.get(sku, [])),
        )
        history[sku].append((Observation(ctx, sale.sold, sale.stocked_out), sale.ordered, sale.demand))
    return history


def forecast_store(db: Session, location: Location, for_date: date) -> list[dict]:
    history = sales_history(db, location.id)
    promos = _promo_days(db)
    lines: list[dict] = []
    for sku in list_skus(db):
        rows = history.get(sku.sku, [])
        ctx = day_context(db, location.id, for_date, sku.sku, promos)
        if ctx is None:
            continue
        model = DemandModel().fit([row[0] for row in rows])
        fc: Forecast = model.forecast(ctx, sku.price_cents, sku.unit_cost, sku.min_display)
        recent = [row[0].sold for row in rows[-14:]]
        recent_days = [row[0].context.day.isoformat() for row in rows[-14:]]
        last_week = next((row for row in rows if row[0].context.day == for_date - timedelta(days=7)), None)
        lines.append(
            {
                "sku": sku.sku,
                "name": sku.name,
                "category": sku.category,
                "program": sku.program,
                "price_cents": sku.price_cents,
                "unit_cost": sku.unit_cost,
                "min_display": sku.min_display,
                "shelf_life_days": sku.shelf_life_days,
                "markdown_pct": sku.markdown_pct,
                "daypart_mix": sku.daypart_mix,
                "forecast": fc.median,
                "low": fc.low,
                "high": fc.high,
                "model_qty": fc.quantity,
                "service_level": fc.service_level,
                "confidence": fc.confidence,
                "training_days": fc.training_days,
                "method": fc.method,
                "drivers": [{"label": d.label, "pct": round(d.pct * 100)} for d in fc.drivers],
                "history": recent,
                "history_days": recent_days,
                "max_sold": max((row[0].sold for row in rows), default=0),
                "habit_qty": round(last_week[0].sold * 1.15 + 1) if last_week else None,
            }
        )
    return lines


def store_backtest(db: Session, location: Location) -> dict:
    latest = db.scalar(select(SalesDay.day).where(SalesDay.location_id == location.id).order_by(SalesDay.day.desc()))
    key = (location.id, latest)
    if key in _BACKTEST_CACHE:
        return _BACKTEST_CACHE[key]
    history = sales_history(db, location.id)
    skus = {sku.sku: sku for sku in list_skus(db)}
    per_sku: list[dict] = []
    daily: dict[date, dict[str, float]] = defaultdict(lambda: {"model": 0.0, "habit": 0.0})
    totals = {"model_waste": 0.0, "model_lost": 0.0, "habit_waste": 0.0, "habit_lost": 0.0}
    for code, rows in history.items():
        sku = skus[code]
        bt = backtest_sku(code, rows, BACKTEST_DAYS, sku.price_cents, sku.unit_cost, sku.min_display)
        if bt is None:
            continue
        mw, ml = bt.model_cost
        hw, hl = bt.habit_cost
        totals["model_waste"] += mw
        totals["model_lost"] += ml
        totals["habit_waste"] += hw
        totals["habit_lost"] += hl
        for d in bt.days:
            daily[d.day]["model"] += max(d.model_qty - d.demand, 0) * sku.unit_cost / 100
            daily[d.day]["habit"] += max(d.habit_qty - d.demand, 0) * sku.unit_cost / 100
        per_sku.append(
            {
                "sku": code,
                "name": sku.name,
                "program": sku.program,
                "habit_waste_usd": round(hw, 2),
                "model_waste_usd": round(mw, 2),
                "habit_lost_usd": round(hl, 2),
                "model_lost_usd": round(ml, 2),
                "habit_error_pct": round(bt.wape("habit_forecast") * 100),
                "model_error_pct": round(bt.wape("model_median") * 100),
            }
        )
    habit_total = totals["habit_waste"] + totals["habit_lost"]
    model_total = totals["model_waste"] + totals["model_lost"]
    weeks = BACKTEST_DAYS / 7
    result = {
        "window_days": BACKTEST_DAYS,
        "habit_waste_usd": round(totals["habit_waste"], 2),
        "model_waste_usd": round(totals["model_waste"], 2),
        "habit_lost_usd": round(totals["habit_lost"], 2),
        "model_lost_usd": round(totals["model_lost"], 2),
        "weekly_savings_usd": round((habit_total - model_total) / weeks, 2),
        "annual_savings_usd": round((habit_total - model_total) / weeks * 52, 2),
        "waste_reduction_pct": round(
            (1 - totals["model_waste"] / totals["habit_waste"]) * 100 if totals["habit_waste"] else 0
        ),
        "per_sku": sorted(per_sku, key=lambda row: -(row["habit_waste_usd"] - row["model_waste_usd"])),
        "daily": [
            {"day": day.isoformat(), "habit_waste_usd": round(v["habit"], 2), "model_waste_usd": round(v["model"], 2)}
            for day, v in sorted(daily.items())
        ],
    }
    _BACKTEST_CACHE[key] = result
    return result


def store_actuals(db: Session, location_id: str, days: int = 28) -> dict:
    latest = db.scalar(select(SalesDay.day).where(SalesDay.location_id == location_id).order_by(SalesDay.day.desc()))
    if latest is None:
        return {"sales_usd": 0.0, "waste_usd": 0.0, "waste_rate_pct": 0, "stockout_days": 0}
    since = latest - timedelta(days=days - 1)
    rows = db.execute(
        select(SalesDay, Sku)
        .join(Sku, SalesDay.sku_id == Sku.id)
        .where(SalesDay.location_id == location_id, SalesDay.day >= since)
    ).all()
    sales = sum(sale.sold * sku.price_cents for sale, sku in rows) / 100
    waste = sum(sale.wasted * sku.unit_cost for sale, sku in rows) / 100
    ordered = sum(sale.ordered for sale, _ in rows)
    wasted = sum(sale.wasted for sale, _ in rows)
    return {
        "sales_usd": round(sales, 2),
        "waste_usd": round(waste, 2),
        "waste_rate_pct": round(wasted / ordered * 100) if ordered else 0,
        "stockout_days": sum(1 for sale, _ in rows if sale.stocked_out),
    }


def waste_anomalies(db: Session, location_id: str) -> list[dict]:
    rows = db.execute(
        select(SalesDay, Sku)
        .join(Sku, SalesDay.sku_id == Sku.id)
        .where(SalesDay.location_id == location_id)
        .order_by(SalesDay.day)
    ).all()
    if not rows:
        return []
    latest = rows[-1][0].day
    recent_start = latest - timedelta(days=ANOMALY_WINDOW - 1)
    baseline_start = recent_start - timedelta(days=28)
    agg: dict[str, dict] = {}
    for sale, sku in rows:
        bucket = agg.setdefault(sku.sku, {"sku": sku, "recent": [0, 0], "baseline": [0, 0, 0]})
        if sale.day >= recent_start:
            bucket["recent"][0] += sale.wasted
            bucket["recent"][1] += sale.ordered
        elif sale.day >= baseline_start:
            bucket["baseline"][0] += sale.wasted
            bucket["baseline"][1] += sale.ordered
            bucket["baseline"][2] += 1
    anomalies = []
    for code, bucket in agg.items():
        recent_wasted, recent_ordered = bucket["recent"]
        base_wasted, base_ordered, base_days = bucket["baseline"]
        if not recent_ordered or base_days < MIN_BASELINE_DAYS:
            continue
        recent_rate = recent_wasted / recent_ordered
        base_rate = base_wasted / base_ordered
        if recent_rate >= max(2 * base_rate, 0.25) and recent_wasted >= 15:
            sku = bucket["sku"]
            anomalies.append(
                {
                    "sku": code,
                    "name": sku.name,
                    "program": sku.program,
                    "recent_rate_pct": round(recent_rate * 100),
                    "baseline_rate_pct": round(base_rate * 100),
                    "units_wasted": recent_wasted,
                    "waste_usd": round(recent_wasted * sku.unit_cost / 100, 2),
                }
            )
    return anomalies


def inventory_for(db: Session, location_id: str) -> dict[str, Inventory]:
    rows = db.execute(
        select(Inventory, Sku.sku).join(Sku, Inventory.sku_id == Sku.id).where(Inventory.location_id == location_id)
    ).all()
    return {sku: inv for inv, sku in rows}
