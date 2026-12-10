"""MediNexus API (FastAPI). Run: uvicorn main:app --reload"""

import json
import logging
import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import db
import engine

try:
    from google import genai
    from google.genai import types
except ImportError:
    genai = None
    types = None

log = logging.getLogger("medinexus")

db.init()
app = FastAPI(title="MediNexus API")

# No CORS middleware: the frontend is served from this same server.

# main.py is in the backend folder; index.html is one folder above it.
INDEX = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "index.html",
)


# ---------- Request models (size limits stop oversized / abusive input) ----------

class StockIn(BaseModel):
    city: str = Field(max_length=40)
    medicine: str = Field(max_length=80)
    facility: str = Field(max_length=80)
    qty: int = Field(ge=0, le=1_000_000)
    user: str = Field("pharmacist", max_length=40)


class ApproveIn(BaseModel):
    city: str = Field(max_length=40)
    medicine_id: int = Field(ge=0)
    to_id: int = Field(ge=0)
    user: str = Field("pharmacist", max_length=40)


class SimIn(BaseModel):
    city: str = Field(max_length=40)
    demand_change: float = Field(30, ge=-50, le=300)
    supplier_delay: int = Field(3, ge=0, le=30)


class ChatIn(BaseModel):
    city: str = Field(max_length=40)
    question: str = Field(min_length=1, max_length=500)


class LoginIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    email: str = Field(min_length=3, max_length=100)


def rows_or_404(city: str) -> list:
    """Return forecast rows for a city or raise 404 if it is unknown."""
    rows = engine.build_rows(city)
    if not rows:
        raise HTTPException(404, "Unknown city")
    return rows


@app.get("/")
def home():
    """Serve the single-page frontend."""
    return FileResponse(INDEX)


@app.get("/script.css")
def css():
    """Serve the stylesheet that index.html links to."""
    css_path = os.path.join(os.path.dirname(INDEX), "script.css")
    return FileResponse(css_path, media_type="text/css")


@app.get("/api/health")
def health():
    """Report that the API is up and whether the AI key is configured."""
    return {"ok": True, "ai": bool(genai and os.getenv("GEMINI_API_KEY"))}


@app.get("/api/inventory")
def inventory(city: str = "Gurugram"):
    """Stock, daily use and expiry per medicine, one value per facility."""
    rows = rows_or_404(city)
    first = rows[0]["medicine_id"]
    meds, order = {}, []

    for row in rows:
        medicine_id = row["medicine_id"]
        if medicine_id not in meds:
            meds[medicine_id] = {
                "n": row["medicine"],
                "s": [],
                "u": [],
                "e": [],
                "x": [],
                "l": row["lead_base"],
                "c": row["cost"],
            }
            order.append(medicine_id)

        medicine = meds[medicine_id]
        medicine["s"].append(row["stock"])
        medicine["u"].append(round(row["daily"], 2))
        medicine["e"].append(row["expiry_w"])
        medicine["x"].append(row["units_at_risk"])

    return {
        "fc": [r["facility"] for r in rows if r["medicine_id"] == first],
        "fs": [r["short"] for r in rows if r["medicine_id"] == first],
        "m": [meds[i] for i in order],
    }


@app.post("/api/stock")
def set_stock(b: StockIn):
    """Set total stock for one medicine at one facility and write an audit entry."""
    with db.get() as c:
        facility = c.execute(
            "SELECT id FROM facilities WHERE city=? AND name=?",
            (b.city, b.facility),
        ).fetchone()
        medicine = c.execute(
            "SELECT id FROM medicines WHERE city=? AND name=?",
            (b.city, b.medicine),
        ).fetchone()

        if not facility or not medicine:
            raise HTTPException(404, "Unknown facility or medicine")

        current = c.execute(
            "SELECT COALESCE(SUM(qty),0) FROM batches "
            "WHERE facility_id=? AND medicine_id=?",
            (facility[0], medicine[0]),
        ).fetchone()[0]

        diff = b.qty - current

        batches = c.execute(
            "SELECT id,qty FROM batches "
            "WHERE facility_id=? AND medicine_id=? ORDER BY expiry DESC",
            (facility[0], medicine[0]),
        ).fetchall()

        for batch in batches:
            if diff == 0:
                break

            step = diff if diff > 0 else -min(-diff, batch["qty"])
            c.execute(
                "UPDATE batches SET qty=qty+? WHERE id=?",
                (step, batch["id"]),
            )
            diff -= step

        if diff > 0:
            c.execute(
                "INSERT INTO batches"
                "(facility_id,medicine_id,batch_no,qty,expiry) "
                "VALUES(?,?,?,?,date('now','+180 day'))",
                (facility[0], medicine[0], "MANUAL", diff),
            )

        db.audit(
            c,
            b.user,
            "STOCK_UPDATED",
            f"{b.medicine} at {b.facility}: {current} -> {b.qty}",
        )

    return {"ok": True}


@app.get("/api/forecast")
def forecast(city: str = "Gurugram"):
    """Stock coverage and shortage risk for every facility and medicine."""
    return [engine.public(r) for r in rows_or_404(city)]


@app.get("/api/expiry")
def expiry(city: str = "Gurugram"):
    """Batch-level expiry risk based on forecast demand."""
    return [
        {
            "facility": row["short"],
            "medicine": row["medicine"],
            "batch_no": batch["batch_no"],
            "qty": batch["qty"],
            "days": batch["days"],
            "units_at_risk": batch["at_risk"],
            "value_at_risk": round(batch["at_risk"] * row["cost"]),
        }
        for row in rows_or_404(city)
        for batch in row["batches"]
    ]


@app.get("/api/transfers/proposals")
def proposals(city: str = "Gurugram"):
    """Suggested stock transfers between facilities."""
    rows_or_404(city)
    return engine.proposals(city)


@app.post("/api/transfers/approve")
def approve(b: ApproveIn):
    """Revalidate a human-approved transfer on the server before moving stock."""
    try:
        return engine.apply_transfer(b.city, b.medicine_id, b.to_id, b.user)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.get("/api/transfers")
def transfers():
    """Latest 20 transfers."""
    with db.get() as c:
        rows = c.execute(
            """
            SELECT
                t.id, t.qty, t.status, t.approved_by, t.created_at,
                m.name medicine, f1.short from_f, f2.short to_f
            FROM transfers t
            JOIN medicines m ON m.id=t.medicine_id
            JOIN facilities f1 ON f1.id=t.from_id
            JOIN facilities f2 ON f2.id=t.to_id
            ORDER BY t.id DESC
            LIMIT 20
            """
        ).fetchall()
        return [dict(row) for row in rows]


@app.get("/api/insights")
def insights(city: str = "Gurugram"):
    """Summary insights for a city."""
    rows_or_404(city)
    return engine.insights(city)


@app.post("/api/simulate")
def simulate(b: SimIn):
    """Simulate a demand change and supplier delay."""
    return engine.simulate(
        b.city,
        1 + b.demand_change / 100,
        b.supplier_delay,
    )


@app.get("/api/audit")
def audit_log():
    """Return the latest 50 audit actions."""
    with db.get() as c:
        rows = c.execute(
            "SELECT ts,user,action,detail FROM audit_log "
            "ORDER BY id DESC LIMIT 50"
        ).fetchall()
        return [dict(row) for row in rows]


@app.post("/api/login")
def login(b: LoginIn):
    """Demo profile only; this endpoint does not implement authentication."""
    if "@" not in b.email:
        raise HTTPException(422, "Invalid email")

    with db.get() as c:
        c.execute(
            "INSERT OR IGNORE INTO users(name,email,role,created_at) "
            "VALUES(?,?,?,datetime('now'))",
            (b.name, b.email, "pharmacist"),
        )
        # Do not expose the email in the public audit log.
        db.audit(c, b.name, "LOGIN", "")

    return {"ok": True}


# Patient endpoints (GET/PUT /api/patients) were removed on purpose.
# Patient records stay in the browser only.


@app.post("/api/reset")
def reset(city: str = "Gurugram"):
    """Restore the demo data for a city."""
    with db.get() as c:
        db.seed_city(c, city)
        db.audit(c, "system", "RESET", city)
    return {"ok": True}


# ---------- AI assistant: intent-aware answers from live MediNexus data ----------

SYSTEM = (
    "You are NexusAI, the assistant of MediNexus, a medicine supply intelligence platform. "
    "Answer the user's exact question using only the supplied live data. "
    "Follow the detected intent and do not replace one topic with a generic shortage answer. "
    "For feedback, give platform improvement suggestions and never claim feedback was saved. "
    "For expiry, discuss batches and expiry risk. "
    "For hospital_stock, discuss facility-wise stock. "
    "For transfers, discuss feasible transfer proposals. "
    "For forecast, discuss stock coverage and predicted shortage risks. "
    "Never invent hospitals, quantities, medicines, batches or dates. "
    "If the data does not contain the requested information, say so clearly. "
    "Keep answers concise and under 150 words. Do not provide clinical advice."
)


def detect_intent(question: str) -> str:
    """Classify a question into feedback, expiry, transfer, forecast, hospital_stock or shortage."""
    q = " ".join(
        question.lower().replace("-", " ").replace("_", " ").split()
    )

    # More specific categories must be checked before general stock terms.
    if any(
        term in q
        for term in (
            "feedback",
            "suggestion",
            "improve platform",
            "improve the app",
            "improve medinexus",
            "user experience",
            "feature request",
        )
    ):
        return "feedback"

    if any(
        term in q
        for term in (
            "expiry",
            "expire",
            "expired",
            "expiring",
            "near expiry",
            "wastage",
            "batch risk",
        )
    ):
        return "expiry"

    if any(
        term in q
        for term in (
            "transfer",
            "redistribution",
            "redistribute",
            "move stock",
            "send stock",
            "surplus stock",
        )
    ):
        return "transfer"

    if any(
        term in q
        for term in (
            "forecast",
            "forecasting",
            "predict",
            "prediction",
            "future demand",
            "upcoming demand",
            "next week",
            "next month",
        )
    ):
        return "forecast"

    if any(
        term in q
        for term in (
            "hospital",
            "facility",
            "location-wise",
            "location wise",
            "which location",
            "which centre",
            "which center",
        )
    ) and any(
        term in q
        for term in (
            "stock",
            "inventory",
            "available",
            "availability",
            "medicine",
            "medicines",
            "low",
            "shortage",
        )
    ):
        return "hospital_stock"

    if any(
        term in q
        for term in (
            "hospital stock",
            "facility stock",
            "stock availability",
            "available stock",
            "total stock",
            "low stock",
            "inventory",
        )
    ):
        return "hospital_stock"

    return "shortage"


def context(city: str, rows: list) -> dict:
    """Build the live-data context sent to the AI or the rules engine."""
    risky_rows = sorted(
        (row for row in rows if row.get("risk") != "Healthy"),
        key=lambda row: row.get("days_left", 999999),
    )[:10]

    facilities = {}
    for row in rows:
        facility_name = (
            row.get("facility")
            or row.get("short")
            or "Unknown facility"
        )
        facility = facilities.setdefault(
            facility_name,
            {
                "facility": facility_name,
                "total_stock": 0,
                "medicines": [],
            },
        )

        stock = row.get("stock", 0) or 0
        facility["total_stock"] += stock
        facility["medicines"].append(
            {
                "medicine": row.get("medicine", "Unknown medicine"),
                "stock": stock,
                "daily_use": round(row.get("daily", 0) or 0, 2),
                "days_left": round(row.get("days_left", 0) or 0, 1),
                "risk": row.get("risk", "Unknown"),
            }
        )

    transfers_data = engine.proposals(city)

    return {
        "city": city,
        "hospital_stock": list(facilities.values()),
        "at_risk": [
            {
                "facility": (
                    row.get("facility")
                    or row.get("short")
                    or "Unknown facility"
                ),
                "medicine": row.get("medicine", "Unknown medicine"),
                "stock": row.get("stock", 0),
                "daily": round(row.get("daily", 0) or 0, 2),
                "days_left": round(row.get("days_left", 0) or 0, 1),
                "days_pess": round(row.get("days_pess", 0) or 0, 1),
                "lead": row.get("lead", 0),
                "safety": row.get("safety", 0),
                "risk": row.get("risk", "Unknown"),
            }
            for row in risky_rows
        ],
        "transfers": [
            {
                "medicine": proposal.get("medicine"),
                "from": proposal.get("from"),
                "to": proposal.get("to"),
                "qty": proposal.get("qty"),
                "status": proposal.get("status"),
                "transit_hours": proposal.get("transit_hours"),
                "explanation": proposal.get("explanation"),
            }
            for proposal in transfers_data
        ],
        "expiring_batches": [
            {
                "facility": (
                    row.get("facility")
                    or row.get("short")
                    or "Unknown facility"
                ),
                "medicine": row.get("medicine", "Unknown medicine"),
                "batch": batch.get("batch_no"),
                "days": batch.get("days"),
                "qty": batch.get("qty", 0),
                "units_at_risk": batch.get("at_risk", 0),
            }
            for row in rows
            for batch in row.get("batches", [])
            if (batch.get("at_risk", 0) or 0) > 0
        ],
    }


def rules_answer(question: str, data: dict) -> str:
    """Answer without an AI key, using simple rules on the live data."""
    intent = detect_intent(question)

    if intent == "feedback":
        return (
            "MediNexus Feedback & Improvement Suggestions:\n"
            "• Add configurable low-stock alerts for each hospital.\n"
            "• Highlight medicines approaching expiry and batches at risk.\n"
            "• Show clear source-to-destination details before approving transfers.\n"
            "• Compare forecast demand with current stock and supplier lead time.\n"
            "• Add filters and downloadable reports for hospital teams.\n\n"
            "These are platform suggestions only; this response does not submit or save feedback."
        )

    if intent == "expiry":
        batches = data["expiring_batches"]
        if not batches:
            return (
                f"Expiry Management for {data['city']}: "
                "No batches with forecasted expiry risk were found in the available data."
            )

        lines = [
            f"{item['medicine']} at {item['facility']}: "
            f"{item['units_at_risk']} units at risk, batch {item['batch']}, "
            f"{item['days']} days to expiry."
            for item in batches[:10]
        ]
        return "Expiry Management — At-Risk Batches:\n" + "\n".join(
            "• " + line for line in lines
        )

    if intent == "transfer":
        feasible = [
            item
            for item in data["transfers"]
            if str(item.get("status", "")).lower() == "feasible"
        ]
        if not feasible:
            return (
                f"Transfer Management for {data['city']}: "
                "No feasible transfer proposals are available in the current data."
            )

        lines = [
            f"{item.get('qty', 'N/A')} units of {item.get('medicine', 'medicine')}: "
            f"{item.get('from', 'source unavailable')} → "
            f"{item.get('to', 'destination unavailable')}; "
            f"transit {item.get('transit_hours', 'N/A')} hours."
            for item in feasible[:10]
        ]
        return "Feasible Stock Transfer Proposals:\n" + "\n".join(
            "• " + line for line in lines
        )

    if intent == "hospital_stock":
        hospitals = data["hospital_stock"]
        if not hospitals:
            return (
                f"Hospital Stock for {data['city']}: "
                "No facility stock data is available."
            )

        lines = []
        for hospital in hospitals[:10]:
            lines.append(
                f"{hospital['facility']}: {hospital['total_stock']} total units."
            )
            flagged = [
                medicine
                for medicine in hospital["medicines"]
                if medicine["risk"] != "Healthy"
            ]
            for medicine in flagged[:3]:
                lines.append(
                    f"  - {medicine['medicine']}: {medicine['stock']} units; "
                    f"{medicine['days_left']} days of stock; "
                    f"risk: {medicine['risk']}."
                )

        return "Hospital-wise Stock Overview:\n" + "\n".join(
            "• " + line for line in lines
        )

    if intent == "forecast":
        rows = data["at_risk"]
        if not rows:
            return (
                f"Forecast for {data['city']}: "
                "No at-risk medicines were identified in the current forecast data."
            )

        lines = [
            f"{item['medicine']} at {item['facility']}: "
            f"{item['days_left']} days of stock remaining "
            f"(pessimistic estimate {item['days_pess']} days); "
            f"supplier lead time {item['lead']} days; risk {item['risk']}."
            for item in rows[:10]
        ]
        return "Demand & Shortage Forecast:\n" + "\n".join(
            "• " + line for line in lines
        )

    rows = data["at_risk"]
    if not rows:
        return (
            f"Shortage Analysis for {data['city']}: "
            "No shortage risks were identified in the current inventory data."
        )

    lines = [
        f"{item['medicine']} at {item['facility']}: "
        f"{item['days_left']} days of stock remaining; "
        f"lead time {item['lead']} days; risk {item['risk']}."
        for item in rows[:10]
    ]
    return "Medicine Shortage Risk Analysis:\n" + "\n".join(
        "• " + line for line in lines
    )


@app.post("/api/chat")
def chat(b: ChatIn):
    """Answer a question with Gemini if a key is set, else with local rules."""
    rows = rows_or_404(b.city)
    data = context(b.city, rows)
    intent = detect_intent(b.question)

    key = os.getenv("GEMINI_API_KEY")
    if genai and key:
        try:
            client = genai.Client(api_key=key)
            response = client.models.generate_content(
                model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
                contents=(
                    f"DETECTED INTENT: {intent}\n"
                    f"QUESTION: {b.question}\n"
                    f"LIVE MEDINEXUS DATA:\n{json.dumps(data, default=str)}"
                ),
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM,
                    max_output_tokens=1500,
                ),
            )

            answer = (response.text or "").strip()
            if answer:
                return {
                    "answer": answer,
                    "source": "gemini",
                    "intent": intent,
                }

        except Exception:
            log.exception("Gemini call failed; using the local rules engine")

    return {
        "answer": rules_answer(b.question, data),
        "source": "rules",
        "intent": intent,
    }
