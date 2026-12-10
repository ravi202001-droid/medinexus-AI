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


# ---------- Health ----------
def test_health_ok():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"] is True


# ---------- Unknown city ----------
@pytest.mark.parametrize(
    "path",
    ["/api/inventory", "/api/forecast", "/api/transfers/proposals"],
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


# ---------- Stock update ----------
def test_stock_update_changes_inventory():
    d = _inventory()
    body = {"city": "Gurugram", "medicine": d["m"][0]["n"],
            "facility": d["fc"][0], "qty": 4321}
    assert client.post("/api/stock", json=body).status_code == 200
    assert _inventory()["m"][0]["s"][0] == 4321


def test_stock_update_unknown_facility_404():
    body = {"city": "Gurugram", "medicine": "X",
            "facility": "No Such Place", "qty": 5}
    assert client.post("/api/stock", json=body).status_code == 404


def test_stock_missing_fields_returns_422():
    assert client.post("/api/stock", json={}).status_code == 422


def test_stock_wrong_type_returns_422():
    d = _inventory()
    body = {"city": "Gurugram", "medicine": d["m"][0]["n"],
            "facility": d["fc"][0], "qty": "abc"}
    assert client.post("/api/stock", json=body).status_code == 422


def test_stock_negative_qty_rejected():
    """Needs qty: int = Field(ge=0) in your stock model."""
    d = _inventory()
    body = {"city": "Gurugram", "medicine": d["m"][0]["n"],
            "facility": d["fc"][0], "qty": -5}
    assert client.post("/api/stock", json=body).status_code == 422


# ---------- Reset ----------
def test_reset_restores_original_data():
    original = _inventory()["m"][0]["s"][0]
    d = _inventory()
    body = {"city": "Gurugram", "medicine": d["m"][0]["n"],
            "facility": d["fc"][0], "qty": original + 999}
    client.post("/api/stock", json=body)
    client.post("/api/reset", params=CITY)
    assert _inventory()["m"][0]["s"][0] == original


# ---------- Chat ----------
def test_chat_falls_back_to_rules_without_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = client.post("/api/chat",
                    json={"city": "Gurugram", "question": "which medicines are low?"})
    assert r.status_code == 200 and r.json()["source"] == "rules"


def test_chat_missing_question_returns_422():
    assert client.post("/api/chat", json={"city": "Gurugram"}).status_code == 422


def test_chat_rejects_huge_question():
    """Needs Field(max_length=500) on ChatIn.question."""
    r = client.post("/api/chat",
                    json={"city": "Gurugram", "question": "a" * 5000})
    assert r.status_code == 422
