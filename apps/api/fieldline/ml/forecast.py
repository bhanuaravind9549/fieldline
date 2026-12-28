"""Store x SKU demand forecasting.

Model: ridge regression on log1p(units sold) with day-of-week, temperature, rain, local event and promo
features. Days that sold out are excluded from training because sales understate demand on those days.
Order quantity uses the newsvendor critical ratio (unit margin / price), so high-margin hot food is stocked
richer and thin-margin sandwiches are stocked leaner.
"""

import math
from dataclasses import dataclass
from datetime import date
from statistics import NormalDist

import numpy as np

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MIN_TRAINING_DAYS = 21
RIDGE_LAMBDA = 1.0
SIGMA_FLOOR = 0.15
NEW_ITEM_SIGMA = 0.45


@dataclass(frozen=True)
class DayContext:
    day: date
    high_f: float
    rain: bool
    event: str | None
    promo: bool


@dataclass(frozen=True)
class Observation:
    context: DayContext
    sold: int
    stocked_out: bool


@dataclass(frozen=True)
class Driver:
    label: str
    pct: float


@dataclass(frozen=True)
class Forecast:
    median: float
    low: float
    high: float
    sigma: float
    quantity: int
    service_level: float
    confidence: str
    training_days: int
    drivers: tuple[Driver, ...]
    method: str


def _features(ctx: DayContext) -> np.ndarray:
    dow = np.zeros(6)
    weekday = ctx.day.weekday()
    if weekday < 6:
        dow[weekday] = 1.0
    return np.concatenate(
        [
            [1.0],
            dow,
            [(ctx.high_f - 70.0) / 20.0, float(ctx.rain), float(bool(ctx.event)), float(ctx.promo)],
        ]
    )


def critical_ratio(price_cents: int, unit_cost: int) -> float:
    ratio = (price_cents - unit_cost) / price_cents
    return min(max(ratio, 0.30), 0.90)


class DemandModel:
    def __init__(self) -> None:
        self.beta: np.ndarray | None = None
        self.sigma: float = NEW_ITEM_SIGMA
        self.training_days = 0
        self.mean_temp = 0.0
        self.fallback_level: float | None = None

    def fit(self, observations: list[Observation]) -> "DemandModel":
        self.training_days = len(observations)
        if len(observations) < MIN_TRAINING_DAYS:
            self.fallback_level = float(np.mean([obs.sold for obs in observations])) if observations else 0.0
            return self
        x = np.vstack([_features(obs.context) for obs in observations])
        observed = np.log1p(np.array([obs.sold for obs in observations], dtype=float))
        censored = np.array([obs.stocked_out for obs in observations])
        penalty = RIDGE_LAMBDA * np.eye(x.shape[1])
        penalty[0, 0] = 0.0

        def solve(target: np.ndarray, rows: np.ndarray) -> np.ndarray:
            xs = x[rows]
            return np.linalg.solve(xs.T @ xs + penalty, xs.T @ target[rows])

        clean_rows = ~censored if (~censored).sum() >= MIN_TRAINING_DAYS else np.ones(len(observations), bool)
        self.beta = solve(observed, clean_rows)
        self.sigma = self._residual_sigma(x[clean_rows], observed[clean_rows])
        # Sold-out days only show a lower bound on demand: replace them with the expected value of a
        # normal truncated at the observed level, then refit (Tobit-style EM).
        target = observed.copy()
        normal = NormalDist()
        for _ in range(5):
            pred = x @ self.beta
            for i in np.flatnonzero(censored):
                a = (observed[i] - pred[i]) / self.sigma
                tail = max(1.0 - normal.cdf(a), 1e-6)
                target[i] = max(observed[i], pred[i] + self.sigma * normal.pdf(a) / tail)
            self.beta = solve(target, np.ones(len(observations), bool))
            self.sigma = self._residual_sigma(x[~censored], observed[~censored]) if (~censored).any() else self.sigma
        self.mean_temp = float(np.mean(x[:, 7]))
        return self

    def _residual_sigma(self, x: np.ndarray, y: np.ndarray) -> float:
        residuals = y - x @ self.beta
        dof = max(len(y) - x.shape[1], 1)
        return max(float(math.sqrt(float(residuals @ residuals) / dof)), SIGMA_FLOOR)

    @property
    def is_fallback(self) -> bool:
        return self.beta is None

    def _log_mean(self, ctx: DayContext) -> float:
        if self.beta is None:
            return math.log1p(self.fallback_level or 0.0)
        return float(_features(ctx) @ self.beta)

    def drivers(self, ctx: DayContext) -> tuple[Driver, ...]:
        if self.beta is None:
            return ()
        beta = self.beta
        dow_effects = np.concatenate([beta[1:7], [0.0]])
        items: list[Driver] = []
        weekday = ctx.day.weekday()
        items.append(Driver(WEEKDAYS[weekday], float(dow_effects[weekday] - dow_effects.mean())))
        temp_term = (ctx.high_f - 70.0) / 20.0 - self.mean_temp
        items.append(Driver(f"{'Cold' if temp_term < 0 else 'Warm'} day ({ctx.high_f:.0f}°F)", float(beta[7] * temp_term)))
        if ctx.rain:
            items.append(Driver("Rain in forecast", float(beta[8])))
        if ctx.event:
            items.append(Driver(ctx.event, float(beta[9])))
        if ctx.promo:
            items.append(Driver("Promo running", float(beta[10])))
        scored = [Driver(item.label, math.expm1(item.pct)) for item in items]
        return tuple(sorted((d for d in scored if abs(d.pct) >= 0.07), key=lambda d: -abs(d.pct)))

    def forecast(self, ctx: DayContext, price_cents: int, unit_cost: int, min_display: int = 0) -> Forecast:
        mu = self._log_mean(ctx)
        sigma = self.sigma if self.beta is not None else NEW_ITEM_SIGMA
        service = critical_ratio(price_cents, unit_cost)
        z = NormalDist().inv_cdf(service)
        median = max(math.expm1(mu), 0.0)
        quantity = max(math.ceil(math.expm1(mu + z * sigma) - 0.25), 0)
        return Forecast(
            median=round(median, 1),
            low=round(max(math.expm1(mu - 1.2816 * sigma), 0.0), 1),
            high=round(max(math.expm1(mu + 1.2816 * sigma), 0.0), 1),
            sigma=round(sigma, 3),
            quantity=max(quantity, min_display),
            service_level=round(service, 2),
            confidence="low" if self.beta is None else ("medium" if sigma > 0.35 else "high"),
            training_days=self.training_days,
            drivers=self.drivers(ctx),
            method="recent average (new item)" if self.beta is None else "ridge regression on log units",
        )


@dataclass(frozen=True)
class BacktestDay:
    day: date
    demand: int
    model_qty: int
    habit_qty: int
    model_median: float
    habit_forecast: int


@dataclass(frozen=True)
class SkuBacktest:
    sku: str
    days: tuple[BacktestDay, ...]
    unit_cost: int
    price_cents: int

    def _cost(self, qty_attr: str) -> tuple[float, float]:
        waste = lost = 0.0
        margin = (self.price_cents - self.unit_cost) / 100.0
        for d in self.days:
            qty = getattr(d, qty_attr)
            waste += max(qty - d.demand, 0) * self.unit_cost / 100.0
            lost += max(d.demand - qty, 0) * margin
        return waste, lost

    @property
    def model_cost(self) -> tuple[float, float]:
        return self._cost("model_qty")

    @property
    def habit_cost(self) -> tuple[float, float]:
        return self._cost("habit_qty")

    def wape(self, attr: str) -> float:
        demand = sum(d.demand for d in self.days)
        if demand == 0:
            return 0.0
        return sum(abs(getattr(d, attr) - d.demand) for d in self.days) / demand


def backtest_sku(
    sku: str,
    history: list[tuple[Observation, int, int]],
    holdout_days: int,
    price_cents: int,
    unit_cost: int,
    min_display: int,
) -> SkuBacktest | None:
    """history rows are (observation, ordered_by_habit, simulated_demand), oldest first."""
    if len(history) <= holdout_days + MIN_TRAINING_DAYS:
        return None
    train = [row[0] for row in history[:-holdout_days]]
    model = DemandModel().fit(train)
    sold_by_day = {row[0].context.day: row[0].sold for row in history}
    days: list[BacktestDay] = []
    for obs, ordered, demand in history[-holdout_days:]:
        fc = model.forecast(obs.context, price_cents, unit_cost, min_display)
        last_week = sold_by_day.get(date.fromordinal(obs.context.day.toordinal() - 7), ordered)
        days.append(
            BacktestDay(
                day=obs.context.day,
                demand=demand,
                model_qty=fc.quantity,
                habit_qty=ordered,
                model_median=fc.median,
                habit_forecast=last_week,
            )
        )
    return SkuBacktest(sku=sku, days=tuple(days), unit_cost=unit_cost, price_cents=price_cents)
