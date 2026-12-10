"""Run from the backend folder:  python -m pytest -q
Setup once:  pip install pytest httpx
"""
import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)
CITY = {"city": "Gurugram"}


@pytest.fixture(autouse=True)
def fresh_data():
    """Start and end every test with clean demo data."""
    client.post("/api/reset", params=CITY)
    yield
    client.post("/api/reset", params=CITY)


def _inventory():
    return client.get("/api/inventory", params=CITY).json()


def _stock_body(qty):
    d = _inventory()
    return {
        "city": "Gurugram",
        "medicine": d["m"][0]["n"],
        "facility": d["fc"][0],
        "qty": qty,
    }


# ---------- Health ----------
def test_health_ok():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"] is True


# ---------- Unknown city ----------
@pytest.mark.parametrize(
    "path",
    ["/api/inventory", "/api/forecast", "/api/transfers/proposals", "/api/insights"],
)
def test_unknown_city_returns_404(path):
    assert client.get(path, params={"city": "Nowhere"}).status_code == 404


# ---------- Inventory ----------
def test_inventory_shape_is_consistent():
    d = _inventory()
    assert len(d["fc"]) == len(d["fs"]) > 0
    for m in d["m"]:
        assert len(m["s"]) == len(m["u"]) == len(d["fc"])
        assert all(x >= 0 for x in m["s"])


# ---------- Forecast ----------
def test_forecast_days_left_is_valid():
    rows = client.get("/api/forecast", params=CITY).json()
    assert rows
    for r in rows:
        assert r["days_left"] >= 0
        assert r["risk"] in ("Critical", "High", "Healthy")


# ---------- Transfers ----------
def test_feasible_transfers_are_sane():
    props = client.get("/api/transfers/proposals", params=CITY).json()
    for p in props:
        if p["status"] == "Feasible":
            assert p["qty"] > 0
            assert p["from_short"] != p["to_short"]


def test_approve_negative_id_rejected():
    body = {"city": "Gurugram", "medicine_id": -1, "to_id": 1}
    assert client.post("/api/transfers/approve", json=body).status_code == 422


# ---------- Stock update ----------
def test_stock_update_changes_inventory():
    assert client.post("/api/stock", json=_stock_body(4321)).status_code == 200
    assert _inventory()["m"][0]["s"][0] == 4321


def test_stock_update_unknown_facility_404():
    body = {"city": "Gurugram", "medicine": "X",
            "facility": "No Such Place", "qty": 5}
    assert client.post("/api/stock", json=body).status_code == 404


def test_stock_missing_fields_returns_422():
    assert client.post("/api/stock", json={}).status_code == 422


def test_stock_wrong_type_returns_422():
    body = _stock_body(1)
    body["qty"] = "abc"
    assert client.post("/api/stock", json=body).status_code == 422


def test_stock_negative_qty_rejected():
    assert client.post("/api/stock", json=_stock_body(-5)).status_code == 422


# ---------- Reset ----------
def test_reset_restores_original_data():
    original = _inventory()["m"][0]["s"][0]
    client.post("/api/stock", json=_stock_body(original + 999))
    client.post("/api/reset", params=CITY)
    assert _inventory()["m"][0]["s"][0] == original


# ---------- Simulation ----------
def test_simulate_ok():
    r = client.post("/api/simulate", json={"city": "Gurugram"})
    assert r.status_code == 200


def test_simulate_rejects_extreme_demand():
    r = client.post("/api/simulate",
                    json={"city": "Gurugram", "demand_change": 999})
    assert r.status_code == 422


# ---------- Login ----------
def test_login_invalid_email_rejected():
    r = client.post("/api/login", json={"name": "A", "email": "abc"})
    assert r.status_code == 422


# ---------- Expiry and audit ----------
def test_expiry_and_audit_ok():
    assert client.get("/api/expiry", params=CITY).status_code == 200
    assert client.get("/api/audit").status_code == 200


# ---------- Chat ----------
def test_chat_falls_back_to_rules_without_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = client.post("/api/chat",
                    json={"city": "Gurugram", "question": "which medicines are low?"})
    assert r.status_code == 200 and r.json()["source"] == "rules"


def test_chat_missing_question_returns_422():
    assert client.post("/api/chat", json={"city": "Gurugram"}).status_code == 422


def test_chat_rejects_huge_question():
    r = client.post("/api/chat",
                    json={"city": "Gurugram", "question": "a" * 5000})
    assert r.status_code == 422
