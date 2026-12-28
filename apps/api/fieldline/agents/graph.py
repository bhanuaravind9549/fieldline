from datetime import date
from operator import add
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from fieldline.agents.runtime import (
    apply_policy,
    as_fact,
    build_proposal,
    driver_text,
    event,
    llm_summary,
    money,
    review,
)
from fieldline.models import Location
from fieldline.tools.knowledge import search_knowledge
from fieldline.tools.reads import (
    active_promos,
    calendar_for,
    forecast_store,
    inventory_for,
    store_backtest,
    store_dict,
    waste_anomalies,
)

NETWORK = "seven_eleven"

KNOWLEDGE_TOPICS = {
    "margin": "ordering by margin thin margin high-margin lost sale wasted unit",
    "min_display": "minimum display sparse case core item",
    "carryover": "carryover stock usable in code inbound subtract",
    "new_item": "new item launches three weeks history confirm by hand",
    "hold_time": "hot food hold time 4 hours batches daypart",
    "markdown": "day-of-expiry markdown 6:00 PM label",
    "anomaly": "waste anomaly review double prior rate franchisee",
    "events": "events weather rain arena football evening batch",
    "promo": "hot food promotion Big Bite roller grill",
}


class AgentState(TypedDict, total=False):
    store: dict[str, Any]
    location_id: str
    for_date: str
    context: dict[str, Any]
    context_ok: bool
    forecasts: list[dict]
    inventory: dict[str, dict]
    anomalies: list[dict]
    backtest: dict
    hits: list[dict]
    citations: dict[str, str]
    lines: list[dict]
    proposal: dict
    events: Annotated[list[dict], add]


def _headline(context: dict) -> str:
    parts = []
    if context.get("rain"):
        parts.append(f"rain and {context['high_f']:.0f}°F")
    else:
        parts.append(f"dry, {context['high_f']:.0f}°F")
    if context.get("event"):
        parts.append(context["event"].split(" · ")[0].lower())
    for promo in context.get("promos") or []:
        parts.append(f"{promo} running")
    return ", ".join(parts)


def build_graph(db: Session, location: Location):
    def supervisor(state: AgentState) -> dict:
        for_date = date.fromisoformat(state["for_date"])
        cal = calendar_for(db, location.id, for_date)
        promos = [p.name for p in active_promos(db, for_date)]
        context = {
            "day": for_date.isoformat(),
            "high_f": cal.high_f if cal else None,
            "rain": cal.rain if cal else None,
            "event": cal.event if cal else None,
            "promos": promos,
        }
        if cal:
            context["headline"] = _headline(context)
        return {
            "store": store_dict(location),
            "context": context,
            "context_ok": cal is not None,
            "events": [
                event(
                    "supervisor",
                    "plan",
                    f"Build tomorrow's fresh and hot food plan for store {location.code}",
                    [
                        as_fact("Store", f"{location.code} · {location.name}"),
                        as_fact("Order for", for_date.strftime("%A %b %d").replace(" 0", " ")),
                        as_fact("Weather", f"{cal.high_f:.0f}°F high, {'rain' if cal.rain else 'dry'}" if cal else None),
                        as_fact("Local event", (cal.event if cal else None) or "None scheduled"),
                        as_fact("Promotions", ", ".join(promos) or "None"),
                        as_fact("Specialists", "Forecast, Catalog, Knowledge, Policy, Action, Critic"),
                    ],
                )
            ],
        }

    def forecast(state: AgentState) -> dict:
        lines = forecast_store(db, location, date.fromisoformat(state["for_date"]))
        backtest = store_backtest(db, location)
        top = sorted(
            ((line["name"], d) for line in lines for d in line["drivers"]),
            key=lambda item: -abs(item[1]["pct"]),
        )[:3]
        return {
            "forecasts": lines,
            "backtest": backtest,
            "events": [
                event(
                    "forecast",
                    "tool",
                    f"Forecast demand for {len(lines)} items",
                    [
                        as_fact("Model", "Ridge regression on log units, censored-demand correction"),
                        as_fact("Features", "Day of week, temperature, rain, local events, promotions"),
                        as_fact("Training window", f"{max((l['training_days'] for l in lines), default=0)} days of store sales"),
                        *[as_fact(name, driver_text(d)) for name, d in top],
                    ],
                ),
                event(
                    "forecast",
                    "result",
                    "Backtest against the current ordering habit",
                    [
                        as_fact("Window", f"Last {backtest['window_days']} days"),
                        as_fact("Waste at cost", f"{money(backtest['habit_waste_usd'])} habit → {money(backtest['model_waste_usd'])} Fieldline"),
                        as_fact("Lost sales at margin", f"{money(backtest['habit_lost_usd'])} habit → {money(backtest['model_lost_usd'])} Fieldline"),
                        as_fact("Net weekly savings", money(backtest["weekly_savings_usd"])),
                    ],
                ),
            ],
        }

    def catalog(state: AgentState) -> dict:
        rows = inventory_for(db, location.id)
        inventory = {
            sku: {"on_hand": row.on_hand, "expiring_today": row.expiring_today, "inbound": row.inbound}
            for sku, row in rows.items()
        }
        anomalies = waste_anomalies(db, location.id)
        fresh = [line for line in state.get("forecasts") or [] if line["program"] == "fresh"]
        usable = sum(max(inventory.get(l["sku"], {}).get("on_hand", 0) - inventory.get(l["sku"], {}).get("expiring_today", 0), 0) for l in fresh)
        expiring = sum(inventory.get(l["sku"], {}).get("expiring_today", 0) for l in fresh)
        inbound = sum(inventory.get(l["sku"], {}).get("inbound", 0) for l in fresh)
        return {
            "inventory": inventory,
            "anomalies": anomalies,
            "events": [
                event(
                    "catalog",
                    "tool",
                    "Read store inventory and waste log",
                    [
                        as_fact("Fresh units usable tomorrow", usable),
                        as_fact("Fresh units expiring today", expiring),
                        as_fact("Already inbound", inbound),
                        as_fact(
                            "Waste spikes",
                            ", ".join(f"{a['name']} ({a['recent_rate_pct']}% vs {a['baseline_rate_pct']}%)" for a in anomalies)
                            or "None",
                        ),
                    ],
                )
            ],
        }

    def knowledge(state: AgentState) -> dict:
        topics = ["margin", "min_display", "carryover", "hold_time"]
        if any(line["confidence"] == "low" for line in state.get("forecasts") or []):
            topics.append("new_item")
        if any(v["expiring_today"] for v in (state.get("inventory") or {}).values()):
            topics.append("markdown")
        if state.get("anomalies"):
            topics.append("anomaly")
        context = state.get("context") or {}
        if context.get("event") or context.get("rain"):
            topics.append("events")
        if context.get("promos"):
            topics.append("promo")
        citations: dict[str, str] = {}
        hits: list[dict] = []
        seen: set[tuple[str, str]] = set()
        for topic in topics:
            found = search_knowledge(KNOWLEDGE_TOPICS[topic], NETWORK, k=1)
            if not found:
                continue
            hit = found[0]
            citations[topic] = f"{hit['doc']} · {hit['section']}"
            if (hit["doc"], hit["section"]) not in seen:
                seen.add((hit["doc"], hit["section"]))
                hits.append(hit)
        return {
            "hits": hits,
            "citations": citations,
            "events": [
                event(
                    "knowledge",
                    "tool",
                    f"Retrieved {len(hits)} store procedures",
                    [as_fact(hit["doc"], hit["section"]) for hit in hits] or [as_fact("Result", "No matching procedure")],
                )
            ],
        }

    def policy(state: AgentState) -> dict:
        inventory = state.get("inventory") or {}
        citations = state.get("citations") or {}
        lines = [apply_policy(line, inventory.get(line["sku"]), citations) for line in state.get("forecasts") or []]
        raised = [l for l in lines if any(r.startswith("Raised to minimum display") for r in l["reasons"])]
        return {
            "lines": lines,
            "events": [
                event(
                    "policy",
                    "decision",
                    "Applied ordering rules",
                    [
                        as_fact("Order quantity rule", "Newsvendor: stock deeper on high-margin items, leaner on thin-margin"),
                        as_fact("Raised to minimum display", ", ".join(l["name"] for l in raised) or "None"),
                        as_fact("Carryover netted", "Usable units and inbound subtracted from fresh orders"),
                        as_fact("Hot food", "Split into breakfast, lunch and evening batches with 4-hour hold"),
                    ],
                )
            ],
        }

    def action(state: AgentState) -> dict:
        proposal = build_proposal(
            store=state["store"],
            for_date=date.fromisoformat(state["for_date"]),
            context=state.get("context") or {},
            lines=state.get("lines") or [],
            anomalies=state.get("anomalies") or [],
            backtest=state["backtest"],
            hits=state.get("hits") or [],
        )
        totals = proposal["totals"]
        return {
            "proposal": proposal,
            "events": [
                event(
                    "action",
                    "decision",
                    "Drafted order, cook plan and markdowns",
                    [
                        as_fact("Fresh order", f"{totals['order_units']} units · {money(totals['order_cost_usd'])}"),
                        as_fact("Same-as-last-week habit", f"{totals['habit_units']} units"),
                        as_fact("Hot food to cook", f"{totals['cook_units']} units"),
                        as_fact("Markdowns tonight", len(proposal["markdowns"])),
                        as_fact("Projected weekly savings", money(proposal["impact"]["amount_usd"])),
                    ],
                )
            ],
        }

    def critic(state: AgentState) -> dict:
        proposal = dict(state.get("proposal") or {})
        result = review(proposal, state.get("hits") or [], bool(state.get("context_ok")))
        proposal["critic_status"] = result["status"]
        proposal["critic_notes"] = result["notes"]
        proposal["needs_human"] = result["status"] == "abstain"
        if result["status"] == "abstain":
            proposal["writes"] = []
        narrative = llm_summary(proposal) if proposal.get("summary") else None
        if narrative:
            proposal["summary"] = narrative
        return {
            "proposal": proposal,
            "events": [
                event(
                    "critic",
                    "critic",
                    {"pass": "Grounding check passed", "pass_with_flags": "Passed with lines to confirm", "abstain": "Abstained"}[
                        result["status"]
                    ],
                    [as_fact("Note", note) for note in result["notes"]],
                )
            ],
        }

    graph = StateGraph(AgentState)
    graph.add_node("supervisor", supervisor)
    graph.add_node("forecast_agent", forecast)
    graph.add_node("catalog_agent", catalog)
    graph.add_node("knowledge_agent", knowledge)
    graph.add_node("policy_agent", policy)
    graph.add_node("action_agent", action)
    graph.add_node("critic_agent", critic)
    graph.add_edge(START, "supervisor")
    graph.add_edge("supervisor", "forecast_agent")
    graph.add_edge("forecast_agent", "catalog_agent")
    graph.add_edge("catalog_agent", "knowledge_agent")
    graph.add_edge("knowledge_agent", "policy_agent")
    graph.add_edge("policy_agent", "action_agent")
    graph.add_edge("action_agent", "critic_agent")
    graph.add_edge("critic_agent", END)
    return graph.compile()


def invoke_order(db: Session, *, location: Location, for_date: date) -> dict:
    result = build_graph(db, location).invoke(
        {"location_id": location.id, "for_date": for_date.isoformat(), "events": []}
    )
    return {"trace": result.get("events") or [], "proposal": result.get("proposal")}
