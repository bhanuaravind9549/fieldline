from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FIELDLINE_DATABASE_URL", f"sqlite:///{(tmp_path / 'fieldline.db').as_posix()}")
    monkeypatch.setenv("FIELDLINE_SECRET_KEY", "test-secret")
    monkeypatch.setenv("FIELDLINE_LLM", "tools_only")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    from fieldline.config import get_settings
    from fieldline.db import reset_engine

    get_settings.cache_clear()
    reset_engine()

    from fieldline.main import create_app

    app = create_app()
    with TestClient(app) as test_client:
        test_client.post(
            "/v1/login",
            json={"email": "maya.chen@worldlink-us.com", "password": "fieldline-demo"},
        ).raise_for_status()
        yield test_client


def _draft(client: TestClient, store: str) -> dict:
    created = client.post("/v1/cases", json={"store_code": store})
    assert created.status_code == 200, created.text
    ran = client.post(f"/v1/cases/{created.json()['id']}/run")
    assert ran.status_code == 200, ran.text
    return ran.json()


def _inventory(client: TestClient, store: str) -> dict:
    return {row["sku"]: row for row in client.get("/v1/inventory").json() if row["store_code"] == store}


def test_backtest_beats_ordering_habit(client: TestClient):
    stores = client.get("/v1/stores").json()
    assert {s["code"] for s in stores} == {"4521", "2804", "1190"}
    for store in stores:
        assert store["backtest"]["weekly_savings_usd"] > 50
        assert store["backtest"]["model_waste_usd"] < store["backtest"]["habit_waste_usd"]


def test_order_draft_runs_all_agents_without_writing(client: TestClient):
    body = _draft(client, "1190")
    assert body["status"] == "awaiting_approval"
    agents = [e["agent"] for e in body["trace"]]
    for agent in ("supervisor", "forecast", "catalog", "knowledge", "policy", "action", "critic"):
        assert agent in agents
    assert all(e["facts"] for e in body["trace"])

    proposal = body["proposal"]
    tools = {w["tool"] for w in proposal["writes"]}
    assert {"submit_fresh_order", "publish_cook_plan", "schedule_markdown", "send_notice"} <= tools
    assert proposal["citations"]

    pizza = next(l for l in proposal["lines"] if l["sku"] == "551021")
    assert any("Arena event" in r for r in pizza["reasons"])
    assert any("Rain" in r for r in pizza["reasons"])
    assert sum(pizza["batches"].values()) == pizza["suggested"]

    assert client.get("/v1/orders").json() == []
    assert all(row["inbound"] == 0 for row in _inventory(client, "1190").values())


def test_new_item_is_flagged_by_critic(client: TestClient):
    proposal = _draft(client, "4521")["proposal"]
    wrap = next(l for l in proposal["lines"] if l["sku"] == "610106")
    assert wrap["confidence"] == "low"
    assert wrap["flags"] and "New item" in wrap["flags"][0]
    assert proposal["critic_status"] == "pass_with_flags"
    assert wrap["suggested"] + wrap["usable_carryover"] >= wrap["min_display"]


def test_approve_with_override_submits_po_and_updates_inbound(client: TestClient):
    body = _draft(client, "4521")
    lines = {l["sku"]: l for l in body["proposal"]["lines"]}
    turkey = lines["610101"]
    override = turkey["suggested"] + 3

    approved = client.post(f"/v1/cases/{body['id']}/approve", json={"quantities": {"610101": override}})
    assert approved.status_code == 200, approved.text
    result = approved.json()
    assert result["status"] == "submitted"
    assert result["execution"]["overrides"] == [
        {"sku": "610101", "name": turkey["name"], "from": turkey["suggested"], "to": override}
    ]

    orders = client.get("/v1/orders").json()
    assert len(orders) == 1
    po_lines = {l["sku"]: l["qty"] for l in orders[0]["lines"]}
    assert po_lines["610101"] == override

    inventory = _inventory(client, "4521")
    assert inventory["610101"]["inbound"] == override
    for sku, line in lines.items():
        if line["program"] == "fresh" and sku != "610101":
            assert inventory[sku]["inbound"] == line["suggested"]

    jobs = client.get("/v1/jobs").json()
    kinds = [j["kind"] for j in jobs]
    assert "cook_plan" in kinds
    assert kinds.count("markdown") == len(body["proposal"]["markdowns"])
    assert client.get("/v1/outbox").json()
    actions = {row["action"] for row in client.get("/v1/audit").json()}
    assert {"order.override", "order.approved", "write.submit_fresh_order", "write.publish_cook_plan"} <= actions

    again = client.post(f"/v1/cases/{body['id']}/approve")
    assert again.status_code == 409


def test_waste_spike_opens_exception(client: TestClient):
    body = _draft(client, "2804")
    anomalies = body["proposal"]["anomalies"]
    assert [a["sku"] for a in anomalies] == ["551020"]
    approved = client.post(f"/v1/cases/{body['id']}/approve")
    assert approved.status_code == 200, approved.text
    tickets = client.get("/v1/tickets").json()
    assert any("Beef Taquito" in t["title"] for t in tickets)


def test_demo_reset_clears_writes(client: TestClient):
    body = _draft(client, "4521")
    client.post(f"/v1/cases/{body['id']}/approve").raise_for_status()
    assert client.get("/v1/orders").json()
    client.post("/v1/demo/reset").raise_for_status()
    assert client.get("/v1/orders").json() == []
    assert client.get("/v1/cases").json() == []
    assert all(row["inbound"] == 0 for row in client.get("/v1/inventory").json())


def test_tenant_reseeds_when_date_rolls_over(client: TestClient):
    from datetime import date, timedelta

    from sqlalchemy import delete

    from fieldline.db import SessionLocal
    from fieldline.models import CalendarDay

    tomorrow = date.today() + timedelta(days=1)
    with SessionLocal() as db:
        db.execute(delete(CalendarDay).where(CalendarDay.day == tomorrow))
        db.commit()
    stores = client.get("/v1/stores").json()
    assert all(s["tomorrow"]["high_f"] is not None for s in stores)
    assert _draft(client, "4521")["proposal"]["critic_status"] != "abstain"


def test_override_validation(client: TestClient):
    body = _draft(client, "1190")
    bad_sku = client.post(f"/v1/cases/{body['id']}/approve", json={"quantities": {"999999": 4}})
    assert bad_sku.status_code == 422
    too_many = client.post(f"/v1/cases/{body['id']}/approve", json={"quantities": {"610101": 10_000}})
    assert too_many.status_code == 422
    assert client.get("/v1/orders").json() == []
