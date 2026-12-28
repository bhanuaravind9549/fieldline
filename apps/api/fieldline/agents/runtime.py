import logging
from datetime import date, datetime, timezone
from typing import Any

from fieldline.config import get_settings

logger = logging.getLogger("fieldline.agents")

SUPPLIER = "DFW Fresh Commissary"
BATCH_TIMES = {"morning": ("06:00", "10:00"), "midday": ("11:00", "15:00"), "evening": ("16:30", "20:30")}
BATCH_LABELS = {"morning": "Breakfast batch", "midday": "Lunch batch", "evening": "Evening batch"}
MARKDOWN_TIME = "18:00"
MARKDOWN_SELL_THROUGH = 0.6
MAX_OVERRIDE_QTY = 500


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def event(agent: str, kind: str, title: str, facts: list[dict[str, str]] | None = None) -> dict:
    return {"ts": _now(), "agent": agent, "kind": kind, "title": title, "facts": facts or []}


def money(value: float) -> str:
    return f"${value:,.0f}" if abs(value) >= 100 else f"${value:,.2f}"


def driver_text(driver: dict) -> str:
    sign = "+" if driver["pct"] > 0 else "−"
    return f"{driver['label']} {sign}{abs(driver['pct'])}%"


def waste_causes(anomaly: dict) -> str:
    if anomaly.get("program") == "hot":
        return "full rollers loaded at open instead of batches, or a new crew member skipping the cook plan."
    return "orders not adjusted for a cold or rainy week, a quantity left high after a promo, or damaged delivery."


def split_batches(total: int, mix: dict[str, float]) -> dict[str, int]:
    parts = {key: total * share for key, share in mix.items() if share > 0}
    floors = {key: int(value) for key, value in parts.items()}
    remainder = total - sum(floors.values())
    for key in sorted(parts, key=lambda k: parts[k] - floors[k], reverse=True)[:remainder]:
        floors[key] += 1
    return floors


def apply_policy(line: dict, inventory: dict | None, citations: dict[str, str]) -> dict:
    """Turns a forecast into an order (fresh) or cook quantity (hot) with plain-language reasons."""
    out = dict(line)
    reasons = [driver_text(d) for d in line["drivers"][:3]]
    margin = round((1 - line["unit_cost"] / line["price_cents"]) * 100)
    if line["service_level"] >= 0.6:
        reasons.append(f"{margin}% margin: stocked above expected demand so it doesn't run out")
    else:
        reasons.append(f"{margin}% margin: ordered close to expected demand to limit waste")
    refs = [citations.get("margin")]
    inv = inventory or {"on_hand": 0, "expiring_today": 0, "inbound": 0}
    out["on_hand"] = inv["on_hand"]
    out["expiring_today"] = inv["expiring_today"]
    out["inbound"] = inv["inbound"]

    if line["program"] == "fresh":
        usable = max(inv["on_hand"] - inv["expiring_today"], 0)
        target = line["model_qty"]
        if line["min_display"] > target:
            reasons.append(f"Raised to minimum display of {line['min_display']}")
            refs.append(citations.get("min_display"))
            target = line["min_display"]
        suggested = max(target - usable - inv["inbound"], 0)
        if usable or inv["inbound"]:
            reasons.append(f"Net of {usable} usable carryover" + (f" and {inv['inbound']} inbound" if inv["inbound"] else ""))
            refs.append(citations.get("carryover"))
        out["usable_carryover"] = usable
        out["target"] = target
        out["suggested"] = suggested
    else:
        out["usable_carryover"] = 0
        out["target"] = line["model_qty"]
        out["suggested"] = line["model_qty"]
        out["batches"] = split_batches(line["model_qty"], line["daypart_mix"])
        refs.append(citations.get("hold_time"))

    out["reasons"] = reasons
    out["policy_refs"] = sorted({ref for ref in refs if ref})
    out["flags"] = []
    return out


def cook_plan_steps(lines: list[dict]) -> list[dict]:
    steps = []
    for line in lines:
        for daypart, units in split_batches(line["suggested"], line["daypart_mix"]).items():
            if units <= 0:
                continue
            start, discard = BATCH_TIMES[daypart]
            steps.append(
                {
                    "time": start,
                    "batch": BATCH_LABELS[daypart],
                    "sku": line["sku"],
                    "name": line["name"],
                    "units": units,
                    "note": f"Hold 4 h · discard unsold at {discard}",
                }
            )
    return sorted(steps, key=lambda step: (step["time"], step["name"]))


def build_proposal(
    *,
    store: dict,
    for_date: date,
    context: dict,
    lines: list[dict],
    anomalies: list[dict],
    backtest: dict,
    hits: list[dict],
) -> dict:
    fresh = [line for line in lines if line["program"] == "fresh"]
    hot = [line for line in lines if line["program"] == "hot"]
    order_units = sum(line["suggested"] for line in fresh)
    order_cost = sum(line["suggested"] * line["unit_cost"] for line in fresh) / 100
    habit_units = sum(line["habit_qty"] or 0 for line in fresh)
    cook_units = sum(line["suggested"] for line in hot)
    expected_sales = sum(min(line["forecast"], line["target"]) * line["price_cents"] for line in lines) / 100
    day_label = for_date.strftime("%a %b %d").replace(" 0", " ")

    markdowns = []
    for line in fresh:
        units = line["expiring_today"]
        if units <= 0 or line["markdown_pct"] <= 0:
            continue
        recovered = units * line["price_cents"] / 100 * (1 - line["markdown_pct"] / 100) * MARKDOWN_SELL_THROUGH
        markdowns.append(
            {
                "sku": line["sku"],
                "name": line["name"],
                "units": units,
                "pct": line["markdown_pct"],
                "at": MARKDOWN_TIME,
                "recovered_usd": round(recovered, 2),
            }
        )
    markdown_recovery = round(sum(m["recovered_usd"] for m in markdowns), 2)

    writes: list[dict] = []
    if order_units:
        writes.append(
            {
                "tool": "submit_fresh_order",
                "summary": f"Submit {order_units} fresh units ({money(order_cost)}) to {SUPPLIER} for delivery {day_label}",
                "payload": {
                    "supplier": SUPPLIER,
                    "delivery_date": for_date.isoformat(),
                    "lines": [
                        {"sku": l["sku"], "name": l["name"], "qty": l["suggested"], "unit_cost": l["unit_cost"]}
                        for l in fresh
                    ],
                },
            }
        )
    steps = cook_plan_steps(hot)
    if steps:
        writes.append(
            {
                "tool": "publish_cook_plan",
                "summary": f"Publish {day_label} hot food cook plan: {cook_units} units in {len({s['batch'] for s in steps})} batches",
                "payload": {"title": f"Hot food cook plan · {day_label}", "due": f"{day_label} 05:45", "steps": steps},
            }
        )
    for m in markdowns:
        writes.append(
            {
                "tool": "schedule_markdown",
                "summary": f"Mark down {m['units']} × {m['name']} {m['pct']}% at 6 PM tonight",
                "payload": {k: m[k] for k in ("sku", "name", "units", "pct", "at")},
            }
        )
    for a in anomalies:
        writes.append(
            {
                "tool": "create_ticket",
                "summary": f"Log a waste review: {a['name']} waste is {a['recent_rate_pct']}% this week vs {a['baseline_rate_pct']}% normal",
                "payload": {
                    "title": f"Waste spike · {a['name']} · store {store['code']}",
                    "severity": "high",
                    "body": (
                        f"{a['units_wasted']} units ({money(a['waste_usd'])} at cost) discarded in the last 7 days: "
                        f"{a['recent_rate_pct']}% of what was {'cooked' if a.get('program') == 'hot' else 'ordered'}, "
                        f"vs {a['baseline_rate_pct']}% over the prior 4 weeks. Likely causes: {waste_causes(a)}"
                    ),
                },
            }
        )

    drivers_summary = context.get("headline") or "a normal day"
    gap = order_units - habit_units
    versus = ""
    if habit_units and gap:
        versus = f" ({abs(gap)} {'more' if gap > 0 else 'fewer'} than a same-as-last-week order)"
    summary = (
        f"{day_label} at store {store['code']}: {drivers_summary}. "
        f"Order {order_units} fresh units for {money(order_cost)}{versus}, "
        f"and cook {cook_units} hot food units in batches by daypart."
    )
    writes.append(
        {
            "tool": "send_notice",
            "summary": f"Send the order summary to the store manager and {store['franchisee']}",
            "payload": {
                "recipient": store["manager_email"],
                "subject": f"Store {store['code']} · fresh order submitted for {day_label}",
                "body": summary,
            },
        }
    )

    return {
        "decision": "submit_order",
        "for_date": for_date.isoformat(),
        "summary": summary,
        "context": context,
        "lines": lines,
        "markdowns": markdowns,
        "anomalies": anomalies,
        "totals": {
            "order_units": order_units,
            "order_cost_usd": round(order_cost, 2),
            "habit_units": habit_units,
            "cook_units": cook_units,
            "expected_sales_usd": round(expected_sales, 2),
        },
        "impact": {
            "label": "Projected weekly savings vs. current ordering habit",
            "amount_usd": round(backtest["weekly_savings_usd"]),
            "annual_usd": round(backtest["annual_savings_usd"]),
            "waste_reduction_pct": backtest["waste_reduction_pct"],
            "habit_waste_usd": backtest["habit_waste_usd"],
            "model_waste_usd": backtest["model_waste_usd"],
            "habit_lost_usd": backtest["habit_lost_usd"],
            "model_lost_usd": backtest["model_lost_usd"],
            "markdown_recovery_usd": markdown_recovery,
            "basis": (
                f"Backtest over the last {backtest['window_days']} days of simulated demand for this store "
                "(demo tenant). Waste at cost, lost sales at unit margin."
            ),
        },
        "citations": [{"doc": hit["doc"], "section": hit["section"]} for hit in hits],
        "writes": writes,
    }


def _refresh_order(proposal: dict) -> None:
    fresh = [l for l in proposal["lines"] if l["program"] == "fresh"]
    units = sum(l["suggested"] for l in fresh)
    cost = sum(l["suggested"] * l["unit_cost"] for l in fresh) / 100
    proposal["totals"]["order_units"] = units
    proposal["totals"]["order_cost_usd"] = round(cost, 2)
    qty = {l["sku"]: l["suggested"] for l in fresh}
    for write in proposal["writes"]:
        if write["tool"] == "submit_fresh_order":
            for item in write["payload"]["lines"]:
                item["qty"] = qty[item["sku"]]
            write["summary"] = f"Submit {units} fresh units ({money(cost)}) to {SUPPLIER}"


def review(proposal: dict, hits: list[dict], context_ok: bool) -> dict:
    """Grounding critic: flags lines a manager must look at; abstains if inputs are missing."""
    notes: list[str] = []
    if not context_ok:
        return {"status": "abstain", "notes": ["No calendar or weather for the order date. Nothing will be submitted."]}
    if not proposal.get("lines"):
        return {"status": "abstain", "notes": ["No sales history for this store. Nothing will be submitted."]}
    if not hits:
        return {"status": "abstain", "notes": ["No store procedure retrieved to ground the order rules."]}

    flagged = 0
    for line in proposal["lines"]:
        if line["confidence"] == "low":
            line["flags"].append(
                f"New item: {line['training_days']} days of sales. Forecast held near the recent average; confirm by hand."
            )
        cap = max(round(line["max_sold"] * 1.5), line["min_display"], 1)
        if line["max_sold"] and line["target"] > cap:
            line["flags"].append(f"Capped at {cap}: forecast exceeded 1.5× the best day on record ({line['max_sold']}).")
            line["suggested"] = max(cap - line["usable_carryover"] - line["inbound"], 0)
            line["target"] = cap
        if line["flags"]:
            flagged += 1
    _refresh_order(proposal)
    if flagged:
        notes.append(f"{flagged} line{'s' if flagged != 1 else ''} flagged for the manager to confirm before approval.")
    if proposal.get("anomalies"):
        notes.append(f"{len(proposal['anomalies'])} waste spike{'s' if len(proposal['anomalies']) != 1 else ''} will be logged as a waste review on approval.")
    notes.append("Every quantity traces to the forecast model, store inventory, or a cited procedure.")
    return {"status": "pass_with_flags" if flagged else "pass", "notes": notes, "flagged": flagged}


class OverrideError(ValueError):
    pass


def apply_overrides(proposal: dict, overrides: dict[str, int]) -> tuple[list[dict], list[dict]]:
    """Applies manager quantity edits to the proposed writes. Returns (writes, changes)."""
    lines = {line["sku"]: line for line in proposal.get("lines") or []}
    changes: list[dict] = []
    for sku, qty in overrides.items():
        if sku not in lines:
            raise OverrideError(f"Item {sku} is not on this order.")
        if not 0 <= qty <= MAX_OVERRIDE_QTY:
            raise OverrideError(f"Quantity for {sku} must be between 0 and {MAX_OVERRIDE_QTY}.")
        if qty != lines[sku]["suggested"]:
            changes.append({"sku": sku, "name": lines[sku]["name"], "from": lines[sku]["suggested"], "to": qty})
    final = {sku: overrides.get(sku, line["suggested"]) for sku, line in lines.items()}

    writes = []
    for write in proposal.get("writes") or []:
        item = {**write, "payload": dict(write["payload"])}
        if item["tool"] == "submit_fresh_order":
            item["payload"]["lines"] = [{**l, "qty": final[l["sku"]]} for l in write["payload"]["lines"]]
            units = sum(l["qty"] for l in item["payload"]["lines"])
            if units == 0:
                continue
            cost = sum(l["qty"] * l["unit_cost"] for l in item["payload"]["lines"]) / 100
            item["summary"] = f"Submit {units} fresh units ({money(cost)}) to {SUPPLIER}"
        elif item["tool"] == "publish_cook_plan":
            hot = [{**lines[sku], "suggested": final[sku]} for sku in lines if lines[sku]["program"] == "hot"]
            item["payload"]["steps"] = cook_plan_steps(hot)
            if not item["payload"]["steps"]:
                continue
        writes.append(item)
    return writes, changes


def llm_summary(proposal: dict) -> str | None:
    settings = get_settings()
    if settings.llm_mode() != "openai":
        return None
    from langchain_openai import ChatOpenAI

    try:
        llm = ChatOpenAI(model=settings.openai_model, api_key=settings.openai_api_key, temperature=0)
        response = llm.invoke(
            [
                (
                    "system",
                    "Rewrite this convenience-store fresh food order summary for a store manager in two short "
                    "sentences. Keep every number exactly. Do not add facts.",
                ),
                ("human", proposal["summary"]),
            ]
        )
    except Exception:
        logger.warning("llm.summary_failed; using templated summary", exc_info=True)
        return None
    return str(response.content)


def as_fact(label: str, value: Any) -> dict[str, str]:
    return {"label": label, "value": "—" if value is None else str(value)}
