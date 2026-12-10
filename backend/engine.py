"""Forecasting, risk scoring, constrained redistribution and what-if simulation."""
import json
import math
import statistics as st
import datetime as dt
from db import get, audit

Z80, Z95 = 1.28, 1.65
SPEED_KMH, HANDLING_H = 30.0, 2.0
COLD_MAX_H = 6.0
MIN_SHELF_DAYS = 14
DONOR_BUFFER_DAYS = 14
HORIZON = 60


def holt(hist, horizon=HORIZON, mult=1.0):
    """Damped-trend Holt forecast with residual-based uncertainty estimate."""
    values = [max(0.0, float(x)) for x in hist] or [0.0]
    alpha, beta, phi = 0.30, 0.10, 0.90
    level, trend = values[0], 0.0
    errors = []
    for actual in values[1:]:
        predicted = max(0.0, level + phi * trend)
        errors.append(actual - predicted)
        previous = level
        level = alpha * actual + (1-alpha) * (level + phi*trend)
        trend = beta * (level-previous) + (1-beta)*phi*trend
    sigma = st.pstdev(errors) if len(errors) > 1 else (st.pstdev(values) if len(values) > 1 else 0.0)
    path, damped_sum = [], 0.0
    for step in range(1, horizon+1):
        damped_sum += phi**step
        path.append(max(0.0, level + damped_sum*trend) * mult)
    return path, sigma * mult


def days_until(stock, path):
    stock = max(0.0, float(stock))
    used = 0.0
    if stock <= 0:
        return 0.0
    for i, demand in enumerate(path):
        demand = max(0.0, demand)
        if demand and used + demand >= stock:
            return i + (stock-used)/demand
        used += demand
    tail = path[-1] if path else 0.0
    return len(path) + (stock-used)/tail if tail > 0 else 999.0


def cum(path, days):
    """Cumulative demand for fractional days; extend the final rate beyond horizon."""
    days = max(0.0, float(days))
    whole = int(days)
    fraction = days - whole
    total = sum(path[:whole])
    if fraction and whole < len(path):
        total += path[whole] * fraction
    elif whole > len(path):
        total += path[-1] * (whole-len(path)+fraction) if path else 0.0
    return total


def haversine(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    h = math.sin((p2-p1)/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(math.radians(b[1]-a[1])/2)**2
    return 6371 * 2 * math.asin(math.sqrt(h))


def build_rows(city, mult=1.0, delay=0):
    """One row per medicine/facility with forecast, safety stock, risk and batch expiry risk."""
    today = dt.date.today()
    with get() as c:
        facilities = c.execute("SELECT * FROM facilities WHERE city=? ORDER BY id", (city,)).fetchall()
        medicines = c.execute("SELECT * FROM medicines WHERE city=? ORDER BY id", (city,)).fetchall()
        batches = c.execute(
            """SELECT b.* FROM batches b JOIN facilities f ON f.id=b.facility_id
               WHERE f.city=? AND b.qty>0 ORDER BY b.expiry,b.id""", (city,)
        ).fetchall()
        history = c.execute(
            """SELECT c.facility_id,c.medicine_id,c.units FROM consumption c
               JOIN facilities f ON f.id=c.facility_id WHERE f.city=? ORDER BY c.day""", (city,)
        ).fetchall()

    batch_map, hist_map = {}, {}
    for batch in batches:
        days = (dt.date.fromisoformat(batch["expiry"]) - today).days
        batch_map.setdefault((batch["facility_id"], batch["medicine_id"]), []).append(
            {"id":batch["id"], "batch_no":batch["batch_no"], "qty":batch["qty"], "days":days}
        )
    for item in history:
        hist_map.setdefault((item["facility_id"], item["medicine_id"]), []).append(item["units"])

    rows = []
    for med in medicines:
        for facility in facilities:
            batch_list = batch_map.get((facility["id"], med["id"]), [])
            stock = sum(b["qty"] for b in batch_list)
            path, sigma = holt(hist_map.get((facility["id"], med["id"])) or [0.0], mult=mult)
            lead = int(med["lead_days"]) + int(delay)
            safety = math.ceil(Z95 * sigma * math.sqrt(max(1, lead)))
            reorder_point = math.ceil(cum(path, lead) + safety)
            expected_days = days_until(stock, path)

            # A cumulative 80% stress path: uncertainty grows with sqrt(time), not linearly.
            stress_path = []
            previous_band = 0.0
            for day, demand in enumerate(path, 1):
                band = Z80 * sigma * math.sqrt(day)
                stress_path.append(demand + max(0.0, band-previous_band))
                previous_band = band
            pessimistic_days = days_until(stock, stress_path)
            risk = (
                "Critical" if expected_days < lead else
                "High" if (pessimistic_days < lead or stock < reorder_point) else
                "Healthy"
            )

            running = 0
            for batch in batch_list:  # FEFO: estimate units remaining when each batch expires
                running += batch["qty"]
                batch["at_risk"] = max(0, min(batch["qty"], math.ceil(running-cum(path, batch["days"]))))
            daily = sum(path[:15])/15 if path else 0.0
            need = max(0, math.ceil(cum(path, lead+30)+safety-stock))
            rows.append({
                "facility_id":facility["id"], "facility":facility["name"], "short":facility["short"],
                "lat":facility["lat"], "lng":facility["lng"], "cold_storage":bool(facility["cold_storage"]),
                "medicine_id":med["id"], "medicine":med["name"], "cost":med["cost"],
                "cold":bool(med["cold_chain"]), "lead":lead, "lead_base":med["lead_days"],
                "stock":stock, "daily":daily, "sigma":sigma, "safety":safety, "rop":reorder_point,
                "f7":sum(path[:7]), "f15":sum(path[:15]), "f30":sum(path[:30]),
                "b7":Z80*sigma*math.sqrt(7), "b15":Z80*sigma*math.sqrt(15), "b30":Z80*sigma*math.sqrt(30),
                "days_left":expected_days, "days_pess":pessimistic_days, "risk":risk, "need":need,
                "proj15":[round(max(0,stock-cum(path,day)),1) for day in range(15)],
                "expiry_w":round(sum(b["qty"]*b["days"] for b in batch_list)/stock) if stock else 0,
                "units_at_risk":sum(b["at_risk"] for b in batch_list), "batches":batch_list, "path":path
            })
    return rows


def public(row):
    return {
        key: (round(value, 2) if isinstance(value, float) else value)
        for key, value in row.items() if key not in ("path", "batches")
    }


def plan(recipient, donors, reserved_batches=None):
    """Choose the best donor while accounting for stock already reserved for earlier proposals."""
    reserved_batches = reserved_batches if reserved_batches is not None else {}
    best, rejected = None, []
    for donor in donors:
        distance = haversine((recipient["lat"],recipient["lng"]), (donor["lat"],donor["lng"])) * 1.3
        hours = distance/SPEED_KMH + HANDLING_H
        keep = math.ceil(cum(donor["path"], donor["lead"]+DONOR_BUFFER_DAYS) + donor["safety"])
        reserved_from_donor = sum(reserved_batches.get(b["id"],0) for b in donor["batches"])
        available = donor["stock"] - keep - reserved_from_donor
        reason = None
        if recipient["cold"] and not recipient["cold_storage"]:
            reason = "recipient has no cold storage"
        elif recipient["cold"] and hours > COLD_MAX_H:
            reason = f"cold-chain transit {hours:.1f} h exceeds the {COLD_MAX_H:.0f} h limit"
        elif hours/24 >= recipient["days_left"]:
            reason = f"would arrive in {hours:.1f} h, after the expected stock-out"
        elif available <= 0:
            reason = f"donor would fall below its minimum stock (needs {keep}, has {donor['stock']}; {reserved_from_donor} already reserved)"
        if reason:
            rejected.append({"facility":donor["short"],"reason":reason})
            continue

        remaining_need = recipient["need"]
        donor_left = available
        allocated = 0
        picks = []
        for batch in donor["batches"]:  # batches are ordered FEFO
            batch_left = batch["qty"] - reserved_batches.get(batch["id"],0)
            if batch_left <= 0:
                continue
            shelf_at_arrival = batch["days"] - math.ceil(hours/24)
            if shelf_at_arrival < MIN_SHELF_DAYS:
                continue
            recipient_capacity = math.floor(recipient["daily"]*shelf_at_arrival-recipient["stock"]-allocated)
            take = min(batch_left, recipient_capacity, remaining_need, donor_left)
            if take > 0:
                picks.append({
                    "batch_id":batch["id"], "batch_no":batch["batch_no"], "qty":take,
                    "expires_in_days":batch["days"], "shelf_at_arrival":shelf_at_arrival,
                    "rescued":min(take,batch["at_risk"])
                })
                allocated += take
                remaining_need -= take
                donor_left -= take
            if remaining_need <= 0 or donor_left <= 0:
                break

        quantity = sum(p["qty"] for p in picks)
        if quantity <= 0:
            rejected.append({"facility":donor["short"],"reason":"no batch has enough remaining shelf life and available quantity"})
            continue
        rescued = sum(p["rescued"] for p in picks)
        score = quantity + 0.5*rescued - 2*hours
        if best is None or score > best["score"]:
            best = {
                "donor":donor, "distance":distance, "hours":hours, "keep":keep,
                "picks":picks, "qty":quantity, "rescued":rescued, "score":score
            }

    result = {
        "medicine":recipient["medicine"], "medicine_id":recipient["medicine_id"],
        "to":recipient["facility"], "to_id":recipient["facility_id"], "to_short":recipient["short"],
        "need":recipient["need"], "severity":recipient["risk"], "rejected":rejected
    }
    explanation = [
        f"{recipient['short']} holds {recipient['stock']} units of {recipient['medicine']}. "
        f"Forecast demand is {recipient['daily']:.1f}/day; stock lasts about {recipient['days_left']:.1f} days "
        f"(stress case {recipient['days_pess']:.1f})."
    ]
    if recipient["days_left"] < recipient["lead"]:
        explanation.append(
            f"Supplier lead time is {recipient['lead']} days, so a new order may arrive "
            f"{recipient['lead']-recipient['days_left']:.1f} days too late."
        )
    if best is None:
        result.update(
            status="No feasible transfer", qty=0, batches=[], checks=[],
            po_qty=math.ceil(recipient["need"]/10)*10,
            explanation=explanation+["No donor passed every configured safety constraint. Raise a purchase order instead."]
        )
        return result

    donor, hours = best["donor"], best["hours"]
    min_shelf = min(p["shelf_at_arrival"] for p in best["picks"])
    explanation.append(
        f"{donor['short']} has {donor['stock']} units; it must retain {best['keep']} units "
        f"for its own lead-time demand and safety buffer."
    )
    if best["rescued"]:
        explanation.append(f"{best['rescued']} transferred units are estimated to be at expiry risk at the donor.")
    explanation.append(
        f"Estimated road distance is {best['distance']:.1f} km and transit is {hours:.1f} hours."
    )
    result.update(
        status="Feasible", qty=best["qty"], batches=best["picks"],
        transit_hours=round(hours,1), distance_km=round(best["distance"],1),
        from_=donor["facility"], from_id=donor["facility_id"], from_short=donor["short"],
        rescued=best["rescued"],
        po_qty=math.ceil(max(0,recipient["need"]-best["qty"])/10)*10,
        explanation=explanation,
        checks=[
            {"name":"Donor keeps minimum stock","ok":True,"detail":f"retains at least {best['keep']} units"},
            {"name":"Batch shelf life at arrival","ok":True,"detail":f"minimum selected shelf life {min_shelf} days; threshold {MIN_SHELF_DAYS}"},
            {"name":"Arrives before stock-out","ok":True,"detail":f"{hours:.1f} h transit vs {recipient['days_left']:.1f} days of cover"},
            {"name":"Cold chain","ok":True,"detail":"recipient storage and configured transit-time rule passed" if recipient["cold"] else "not required"},
            {"name":"Recipient can use stock before expiry","ok":True,"detail":"estimated demand before expiry covers transferred quantity"}
        ]
    )
    result["from"] = result.pop("from_")
    return result


def proposals(city, mult=1.0, delay=0, rows=None):
    """Generate urgency-ordered proposals with a shared reservation ledger."""
    all_rows = rows if rows is not None else build_rows(city,mult,delay)
    reserved = {}
    output = []
    recipients = sorted(
        (r for r in all_rows if r["risk"] != "Healthy" and r["need"] > 0),
        key=lambda r:(r["days_left"], 0 if r["risk"]=="Critical" else 1, r["medicine_id"], r["facility_id"])
    )
    for recipient in recipients:
        donors = [r for r in all_rows if r["medicine_id"]==recipient["medicine_id"] and r is not recipient]
        proposal = plan(recipient,donors,reserved)
        output.append(proposal)
        if proposal["status"] == "Feasible":
            for batch in proposal["batches"]:
                reserved[batch["batch_id"]] = reserved.get(batch["batch_id"],0) + batch["qty"]
    return output


def apply_transfer(city, medicine_id, to_id, user):
    """Recalculate and apply exact batch movements inside one write-locked transaction."""
    with get() as c:
        c.execute("BEGIN IMMEDIATE")
        # The write lock prevents another approval or stock update from changing the plan mid-commit.
        rows = build_rows(city)
        proposal = next(
            (p for p in proposals(city,rows=rows)
             if p["medicine_id"]==medicine_id and p["to_id"]==to_id and p["status"]=="Feasible"),
            None
        )
        if proposal is None:
            raise ValueError("No valid transfer: stock changed or a safety constraint failed")

        donor_id = proposal["from_id"]
        total_moved = 0
        for pick in proposal["batches"]:
            batch = c.execute(
                "SELECT * FROM batches WHERE id=? AND facility_id=? AND medicine_id=?",
                (pick["batch_id"],donor_id,medicine_id)
            ).fetchone()
            if batch is None or batch["qty"] < pick["qty"]:
                raise ValueError("A selected donor batch changed; transfer cancelled")
            update = c.execute(
                "UPDATE batches SET qty=qty-? WHERE id=? AND facility_id=? AND medicine_id=? AND qty>=?",
                (pick["qty"],pick["batch_id"],donor_id,medicine_id,pick["qty"])
            )
            if update.rowcount != 1:
                raise ValueError("Donor batch quantity changed; transfer cancelled")

            existing = c.execute(
                """SELECT id FROM batches WHERE facility_id=? AND medicine_id=?
                   AND batch_no=? AND expiry=?""",
                (to_id,medicine_id,batch["batch_no"],batch["expiry"])
            ).fetchone()
            if existing:
                c.execute("UPDATE batches SET qty=qty+? WHERE id=?",(pick["qty"],existing["id"]))
            else:
                c.execute(
                    """INSERT INTO batches(facility_id,medicine_id,batch_no,qty,expiry)
                       VALUES(?,?,?,?,?)""",
                    (to_id,medicine_id,batch["batch_no"],pick["qty"],batch["expiry"])
                )
            total_moved += pick["qty"]

        if total_moved != proposal["qty"]:
            raise ValueError("Transfer quantity mismatch; all changes rolled back")

        c.execute(
            """INSERT INTO transfers(city,medicine_id,from_id,to_id,qty,batches,status,
               explanation,approved_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (city,medicine_id,donor_id,to_id,total_moved,json.dumps(proposal["batches"]),
             "Completed"," ".join(proposal["explanation"]),str(user)[:120],
             dt.datetime.now().isoformat(timespec="seconds"))
        )
        audit(c,user,"TRANSFER_APPROVED",
              f"{total_moved} x {proposal['medicine']}: {proposal['from_short']} -> {proposal['to_short']}")
        return proposal


def simulate(city, mult, delay):
    base_rows = build_rows(city)
    scenario_rows = build_rows(city,mult,delay)
    baseline = {(r["facility_id"],r["medicine_id"]):r for r in base_rows}
    changed = []
    
    for scenario in scenario_rows:
        base = baseline[(scenario["facility_id"],scenario["medicine_id"])]
        if scenario["risk"] != "Healthy" or base["risk"] != scenario["risk"]:
            changed.append({
                "facility":scenario["short"],"medicine":scenario["medicine"],
                "days_before":round(base["days_left"],1),"days_after":round(scenario["days_left"],1),
                "risk_before":base["risk"],"risk_after":scenario["risk"],
                "extra_need":max(0,scenario["need"]-base["need"])
            })
            
    planned = proposals(city,mult,delay,scenario_rows)
    needed = sum(p["need"] for p in planned)
    covered = sum(p["qty"] for p in planned)
    summary = {
        "newly_at_risk":sum(1 for r in changed if r["risk_before"]=="Healthy" and r["risk_after"]!="Healthy"),
        "extra_units":sum(r["extra_need"] for r in changed),
        "units_needed":needed,"covered_by_transfers":covered,
        "gap_to_procure":max(0,needed-covered)
    }
    return {"summary":summary,"rows":changed,"proposals":planned}


def insights(city):
    all_rows = build_rows(city)
    proposal_map = {
        (p["medicine_id"],p["to_id"]):p for p in proposals(city,rows=all_rows)
        }
    output = []
    
    for row in sorted((r for r in all_rows if r["risk"]!="Healthy"),key=lambda r:r["days_left"]):
        proposal = proposal_map.get((row["medicine_id"],row["facility_id"]))
        facts = [
            f"Stock {row['stock']} units; forecast {row['daily']:.1f}/day (80% 7-day demand band ±{row['b7']:.0f}).",
            f"Expected stock-out in {row['days_left']:.1f} days (stress case {row['days_pess']:.1f}); supplier lead time {row['lead']} days.",
            f"Safety stock {row['safety']} units; reorder point {row['rop']} units."
        ]
        
        if proposal and proposal["status"]=="Feasible":
            action = f"Transfer {proposal['qty']} units from {proposal['from_short']} ({proposal['transit_hours']} h estimated transit)"
            if proposal["po_qty"]:
                action += f", then procure {proposal['po_qty']} additional units."
            else:
                action += "."
        else:
            action = f"Procure {math.ceil(row['need']/10)*10} units; no donor passed the configured checks."
        output.append({"severity":row["risk"],"title":f"{row['medicine']} at {row['short']}","facts":facts,"action":action})
    return output