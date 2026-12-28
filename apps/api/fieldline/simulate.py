"""Deterministic synthetic store history for the demo tenant.

Demand is driven by store traffic, day of week, temperature, rain, local events and promos.
The recorded order quantities follow the common manual habit: last week's same-day sales plus a buffer,
which ignores weather and events. That habit is the baseline Fieldline is measured against.
"""

import math
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np

HISTORY_DAYS = 112
SEED = 7111


@dataclass(frozen=True)
class ItemSpec:
    sku: str
    name: str
    category: str
    program: str
    price_cents: int
    unit_cost: int
    shelf_life_days: int
    min_display: int
    markdown_pct: int
    base: float
    daypart_mix: dict[str, float]
    rain: float = 0.0
    heat: float = 0.0
    event: float = 0.1
    promo: float = 0.0
    launched_days_ago: int | None = None


@dataclass(frozen=True)
class StoreSpec:
    code: str
    name: str
    kind: str
    franchisee: str
    manager_email: str
    profile: str
    traffic: float
    weekday: tuple[float, ...]
    item_lift: dict[str, float] = field(default_factory=dict)
    event_label: str | None = None
    event_rate: float = 0.0
    event_weekdays: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    over_order: dict[str, float] = field(default_factory=dict)


ITEMS: tuple[ItemSpec, ...] = (
    ItemSpec("610101", "Turkey & Cheddar Sandwich", "sandwich", "fresh", 599, 310, 3, 4, 30, 14,
             {"morning": 0.25, "midday": 0.55, "evening": 0.20}, rain=-0.05, heat=0.02),
    ItemSpec("610102", "Italian Sub", "sandwich", "fresh", 649, 340, 3, 3, 30, 9,
             {"morning": 0.15, "midday": 0.60, "evening": 0.25}, rain=-0.05),
    ItemSpec("610103", "Chicken Caesar Salad", "salad", "fresh", 699, 370, 2, 2, 40, 6,
             {"morning": 0.10, "midday": 0.65, "evening": 0.25}, rain=-0.18, heat=0.22),
    ItemSpec("610104", "Fresh Fruit Cup", "fruit", "fresh", 399, 180, 3, 3, 40, 8,
             {"morning": 0.45, "midday": 0.40, "evening": 0.15}, rain=-0.10, heat=0.28),
    ItemSpec("610105", "Sausage & Egg Breakfast Burrito", "breakfast", "fresh", 349, 150, 3, 4, 30, 16,
             {"morning": 0.80, "midday": 0.15, "evening": 0.05}, rain=0.08, heat=-0.05),
    ItemSpec("610106", "Spicy Chicken Wrap", "sandwich", "fresh", 629, 320, 2, 2, 30, 7,
             {"morning": 0.10, "midday": 0.60, "evening": 0.30}, rain=-0.05, launched_days_ago=10),
    ItemSpec("551019", "Big Bite Quarter Pound Hot Dog", "roller", "hot", 249, 70, 0, 0, 0, 22,
             {"morning": 0.10, "midday": 0.50, "evening": 0.40}, rain=0.15, heat=-0.08, event=0.35, promo=0.55),
    ItemSpec("551020", "Beef Taquito", "roller", "hot", 199, 55, 0, 0, 0, 26,
             {"morning": 0.15, "midday": 0.45, "evening": 0.40}, rain=0.12, heat=-0.06, event=0.25),
    ItemSpec("551021", "Pepperoni Pizza Slice", "pizza", "hot", 299, 80, 0, 0, 0, 18,
             {"morning": 0.05, "midday": 0.45, "evening": 0.50}, rain=0.20, heat=-0.05, event=0.60),
    ItemSpec("551022", "Chicken Wings 6 pc", "wings", "hot", 699, 240, 0, 0, 0, 8,
             {"morning": 0.00, "midday": 0.30, "evening": 0.70}, rain=0.10, event=0.80),
)

STORES: tuple[StoreSpec, ...] = (
    StoreSpec(
        code="4521",
        name="Plano · Preston & Park",
        kind="Suburban · school corridor",
        franchisee="Patel Retail Holdings LLC",
        manager_email="store4521.manager@franchisee.example",
        profile="Weekday breakfast and after-school rush; Friday-night football in the fall",
        traffic=1.0,
        weekday=(1.05, 1.05, 1.05, 1.08, 1.12, 0.85, 0.80),
        item_lift={"610105": 1.30, "610104": 1.20, "551021": 1.10},
        event_label="Home football game · Plano Senior High",
        event_rate=0.85,
        event_weekdays=(4,),
    ),
    StoreSpec(
        code="2804",
        name="Richardson · Belt Line & Coit",
        kind="Commuter corridor",
        franchisee="Patel Retail Holdings LLC",
        manager_email="store2804.manager@franchisee.example",
        profile="Commuter coffee and roller grill; light weekends",
        traffic=0.9,
        weekday=(1.10, 1.10, 1.10, 1.10, 1.05, 0.80, 0.75),
        item_lift={"551020": 1.20, "551019": 1.15},
        event_label="Community event · Breckinridge Park",
        event_rate=0.04,
        over_order={"551020": 1.9},
    ),
    StoreSpec(
        code="1190",
        name="Dallas · Downtown Main St",
        kind="Urban office + arena traffic",
        franchisee="Lone Star Convenience Partners",
        manager_email="store1190.manager@franchisee.example",
        profile="Office lunch peak, arena nights, quiet weekends",
        traffic=1.2,
        weekday=(1.10, 1.15, 1.15, 1.15, 1.05, 0.75, 0.70),
        item_lift={"610101": 1.40, "610102": 1.30, "610103": 1.60, "551022": 1.30},
        event_label="Arena event downtown · 7:30 PM",
        event_rate=0.22,
    ),
)

OVER_ORDER_DAYS = 6
PROMO_CODE = "BIGBITE-2FOR3"
PROMO_SKU = "551019"


def promo_windows(today: date) -> list[tuple[date, date]]:
    return [
        (today - timedelta(days=84), today - timedelta(days=78)),
        (today - timedelta(days=49), today - timedelta(days=43)),
        (today - timedelta(days=21), today - timedelta(days=15)),
        (today + timedelta(days=1), today + timedelta(days=7)),
    ]


def in_promo(day: date, windows: list[tuple[date, date]]) -> bool:
    return any(start <= day <= end for start, end in windows)


@dataclass
class CalendarRow:
    store: str
    day: date
    high_f: float
    rain: bool
    event: str | None


@dataclass
class SalesRow:
    store: str
    sku: str
    day: date
    ordered: int
    sold: int
    wasted: int
    stocked_out: bool
    demand: int


@dataclass
class InventoryRow:
    store: str
    sku: str
    on_hand: int
    expiring_today: int


@dataclass
class History:
    calendar: list[CalendarRow]
    sales: list[SalesRow]
    inventory: list[InventoryRow]


def _seasonal_high(day: date) -> float:
    doy = day.timetuple().tm_yday
    return 66.0 + 22.0 * math.cos(2 * math.pi * (doy - 200) / 365.0)


def _is_football_season(day: date) -> bool:
    return day.month in (9, 10, 11)


def build_calendar(today: date, rng: np.random.Generator) -> list[CalendarRow]:
    rows: list[CalendarRow] = []
    tomorrow = today + timedelta(days=1)
    days = [today - timedelta(days=offset) for offset in range(HISTORY_DAYS, 0, -1)]
    regional = {day: (_seasonal_high(day) + rng.normal(0, 6.0), bool(rng.random() < 0.22)) for day in days}
    regional[tomorrow] = (52.0, True)
    for store in STORES:
        for day in [*days, tomorrow]:
            high, rain = regional[day]
            event = None
            if store.event_label and day.weekday() in store.event_weekdays:
                season_ok = store.code != "4521" or _is_football_season(day)
                if season_ok and rng.random() < store.event_rate:
                    event = store.event_label
            if day == tomorrow:
                event = store.event_label if store.code == "1190" else None
            rows.append(CalendarRow(store.code, day, round(high + rng.normal(0, 1.0), 1), rain, event))
    return rows


def expected_demand(item: ItemSpec, store: StoreSpec, row: CalendarRow, promo: bool) -> float:
    lam = item.base * store.traffic * store.item_lift.get(item.sku, 1.0)
    lam *= store.weekday[row.day.weekday()]
    lam *= math.exp(item.heat * (row.high_f - 70.0) / 20.0)
    if row.rain:
        lam *= 1.0 + item.rain
    if row.event:
        lam *= 1.0 + item.event
    if promo:
        lam *= 1.0 + item.promo
    return lam


def build_history(today: date | None = None) -> History:
    today = today or date.today()
    rng = np.random.default_rng(SEED)
    calendar = build_calendar(today, rng)
    by_key = {(row.store, row.day): row for row in calendar}
    windows = promo_windows(today)
    sales: list[SalesRow] = []
    inventory: list[InventoryRow] = []

    for store in STORES:
        for item in ITEMS:
            sold_by_day: dict[date, int] = {}
            start = HISTORY_DAYS if item.launched_days_ago is None else item.launched_days_ago
            for offset in range(start, 0, -1):
                day = today - timedelta(days=offset)
                cal = by_key[(store.code, day)]
                promo = item.sku == PROMO_SKU and in_promo(day, windows)
                lam = expected_demand(item, store, cal, promo) * float(np.exp(rng.normal(0, 0.12)))
                demand = int(rng.poisson(lam))

                last_week = sold_by_day.get(day - timedelta(days=7))
                if last_week is None:
                    ordered = round(item.base * store.traffic * store.item_lift.get(item.sku, 1.0) * 1.15)
                else:
                    ordered = round(last_week * 1.15 + 1)
                if offset <= OVER_ORDER_DAYS and item.sku in store.over_order:
                    ordered = round(ordered * store.over_order[item.sku])
                ordered = max(ordered, item.min_display)

                sold = min(ordered, demand)
                sold_by_day[day] = sold
                sales.append(
                    SalesRow(store.code, item.sku, day, ordered, sold, ordered - sold, demand > ordered, demand)
                )

            if item.program == "fresh":
                on_hand = int(rng.integers(2, 8))
                expiring = min(on_hand, int(rng.integers(1, 5))) if rng.random() < 0.5 else 0
            else:
                on_hand = int(rng.integers(140, 220))
                expiring = 0
            inventory.append(InventoryRow(store.code, item.sku, on_hand, expiring))

    return History(calendar=calendar, sales=sales, inventory=inventory)
