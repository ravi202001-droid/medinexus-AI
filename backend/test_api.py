"""Run from the folder that contains main.py:  python -m pytest -q
Setup once:  pip install pytest httpx
"""
import pytest 
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_data():
    """Start and end every test with clean demo data."""
    client.post("/api/reset", params={"city": "Gurugram"})
    yield
    client.post("/api/reset", params={"city": "Gurugram"})


def test_health_ok():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_unknown_city_returns_404():
    assert client.get("/api/inventory", params={"city": "Nowhere"}).status_code == 404
    assert client.get("/api/forecast", params={"city": "Nowhere"}).status_code == 404


def test_inventory_shape_is_consistent():
    d = client.get("/api/inventory", params={"city": "Gurugram"}).json()
    assert len(d["fc"]) == len(d["fs"]) > 0
    for m in d["m"]:
        assert len(m["s"]) == len(m["u"]) == len(d["fc"])  # one value per facility
        assert all(x >= 0 for x in m["s"])                 # no negative stock


def test_forecast_days_left_is_valid():
    rows = client.get("/api/forecast", params={"city": "Gurugram"}).json()
    assert rows
    for r in rows:
        assert r["days_left"] >= 0
        assert r["risk"] in ("Critical", "High", "Healthy")


def test_feasible_transfers_are_sane():
    props = client.get("/api/transfers/proposals", params={"city": "Gurugram"}).json()
    for p in props:
        if p["status"] == "Feasible":
            assert p["qty"] > 0
            assert p["from_short"] != p["to_short"]


def test_stock_update_changes_inventory():
    d = client.get("/api/inventory", params={"city": "Gurugram"}).json()
    body = {"city": "Gurugram", "medicine": d["m"][0]["n"], "facility": d["fc"][0], "qty": 4321}
    assert client.post("/api/stock", json=body).status_code == 200
    after = client.get("/api/inventory", params={"city": "Gurugram"}).json()
    assert after["m"][0]["s"][0] == 4321


def test_stock_update_unknown_facility_404():
    body = {"city": "Gurugram", "medicine": "X", "facility": "No Such Place", "qty": 5}
    assert client.post("/api/stock", json=body).status_code == 404


def test_chat_falls_back_to_rules_without_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = client.post("/api/chat", json={"city": "Gurugram", "question": "which medicines are low?"})
    assert r.status_code == 200 and r.json()["source"] == "rules"


def test_chat_rejects_huge_question():
    """Passes after you add Field(max_length=500) to ChatIn (see review)."""
    r = client.post("/api/chat", json={"city": "Gurugram", "question": "a" * 5000})
    assert r.status_code == 422