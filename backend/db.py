"""SQLite schema and simulated seed data for MediNexus."""
import math, os, random, sqlite3, datetime as dt

SEED_VERSION = 3  # bump to re-seed existing databases
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "medinexus.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS facilities(id INTEGER PRIMARY KEY, city TEXT, name TEXT, short TEXT, lat REAL, lng REAL, cold_storage INTEGER);
CREATE TABLE IF NOT EXISTS medicines(id INTEGER PRIMARY KEY, city TEXT, name TEXT, cost REAL, lead_days INTEGER, cold_chain INTEGER);
CREATE TABLE IF NOT EXISTS batches(id INTEGER PRIMARY KEY, facility_id INTEGER REFERENCES facilities(id), medicine_id INTEGER REFERENCES medicines(id), batch_no TEXT, qty INTEGER CHECK(qty>=0), expiry TEXT);
CREATE TABLE IF NOT EXISTS consumption(facility_id INTEGER, medicine_id INTEGER, day TEXT, units REAL, PRIMARY KEY(facility_id, medicine_id, day));
CREATE TABLE IF NOT EXISTS transfers(id INTEGER PRIMARY KEY, city TEXT, medicine_id INTEGER, from_id INTEGER, to_id INTEGER, qty INTEGER, batches TEXT, status TEXT, explanation TEXT, approved_by TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, ts TEXT, user TEXT, action TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, role TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS patients(id INTEGER PRIMARY KEY, data TEXT);
"""

# facility: name, short name, lat, lng, has cold storage  (coordinates are approximate / simulated)
FAC = {
    "Gurugram": [("Gurugram Civil Hospital", "Civil Hospital", 28.4595, 77.0266, 1), ("Sector 14 Clinic", "Sector 14", 28.4744, 77.0266, 1), ("Sohna Health Centre", "Sohna HC", 28.2467, 77.0719, 0)],
    "Delhi": [("Delhi Central Hospital", "Central Hosp.", 28.6139, 77.2090, 1), ("Dwarka Clinic", "Dwarka", 28.5921, 77.0460, 1), ("Rohini Health Centre", "Rohini HC", 28.7495, 77.0565, 0)],
    "Challenge Demo": [("Facility A", "Facility A", 28.46, 77.02, 1), ("Facility B", "Facility B", 28.50, 77.08, 1), ("Facility C", "Facility C", 28.43, 77.10, 1)],
}
# medicine: name, stock[3], daily use[3], days to expiry[3], supplier lead days, unit cost, cold chain
MEDS = {
    
    "Gurugram": [("Paracetamol 500mg", [1500, 260, 80], [60, 25, 20], [220, 170, 35], 4, 2, 0), ("Amoxicillin 250mg", [180, 320, 150], [40, 30, 12], [300, 240, 200], 7, 6, 0),
        ("Insulin Glargine", [90, 40, 12], [10, 5, 2], [120, 90, 150], 6, 350, 1), ("ORS Sachet", [900, 150, 500], [30, 25, 10], [400, 300, 45], 3, 1, 0),
        ("Metformin 500mg", [600, 420, 60], [40, 28, 12], [260, 190, 210], 5, 3, 0), ("Salbutamol Inhaler", [60, 95, 20], [8, 4, 3], [150, 20, 180], 8, 120, 0),
        ("Ceftriaxone Inj", [400, 300, 150], [25, 8, 10], [90, 25, 120], 5, 28, 0), ("Atorvastatin 10mg", [700, 500, 300], [30, 22, 14], [300, 260, 15], 6, 4, 0)],
    "Delhi": [("Paracetamol 500mg", [2100, 1400, 150], [85, 20, 22], [240, 40, 180], 4, 2, 0), ("Amoxicillin 250mg", [110, 1300, 200], [40, 25, 12], [300, 200, 210], 7, 6, 0),
        ("Insulin Glargine", [70, 55, 30], [9, 6, 3], [110, 100, 140], 6, 350, 1), ("ORS Sachet", [1200, 300, 420], [40, 25, 9], [380, 300, 35], 3, 1, 0),
        ("Metformin 500mg", [500, 380, 45], [38, 25, 12], [250, 180, 200], 5, 3, 0), ("Salbutamol Inhaler", [75, 30, 60], [8, 5, 3], [150, 140, 60], 8, 120, 0),
        ("Ceftriaxone Inj", [500, 120, 200], [22, 8, 10], [85, 30, 110], 5, 28, 0), ("Atorvastatin 10mg", [800, 350, 260], [35, 20, 12], [300, 250, 90], 6, 4, 0)],
    "Challenge Demo": [("Medicine X", [5, 100, 20], [1.25, 2, 3], [100, 30, 90], 5, 12, 0), ("Medicine Y", [80, 10, 15], [4, 2, 2], [90, 60, 60], 4, 25, 0), ("Medicine Z", [20, 15, 120], [3, 2, 4], [60, 60, 25], 5, 8, 0)],
}


def get():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def audit(c, user, action, detail):
    c.execute("INSERT INTO audit_log(ts,user,action,detail) VALUES(?,?,?,?)", (dt.datetime.now().isoformat(timespec="seconds"), user, action, detail))


def seed_city(c, city):
    """(Re)create one city's facilities, batches and 30 days of simulated consumption."""
    fids = [r[0] for r in c.execute("SELECT id FROM facilities WHERE city=?", (city,))]
    for f in fids:
        c.execute("DELETE FROM batches WHERE facility_id=?", (f,))
        c.execute("DELETE FROM consumption WHERE facility_id=?", (f,))
    c.execute("DELETE FROM transfers WHERE city=?", (city,))
    c.execute("DELETE FROM facilities WHERE city=?", (city,))
    c.execute("DELETE FROM medicines WHERE city=?", (city,))
    today = dt.date.today()
    fid = [c.execute("INSERT INTO facilities(city,name,short,lat,lng,cold_storage) VALUES(?,?,?,?,?,?)", (city, *f)).lastrowid for f in FAC[city]]
    for name, stock, use, exp, lead, cost, cold in MEDS[city]:
        mid = c.execute("INSERT INTO medicines(city,name,cost,lead_days,cold_chain) VALUES(?,?,?,?,?)", (city, name, cost, lead, cold)).lastrowid
        abbr = "".join(w[0] for w in name.split()).upper()[:3]
        for j, f in enumerate(fid):
            rng = random.Random(f"{city}{name}{j}")
            first = round(stock[j] * 0.9)  # two batches: 90% expiring on the listed date, 10% much later
            for i, (q, d) in enumerate([(first, exp[j]), (stock[j] - first, exp[j] + 90)], 1):
                if q > 0:
                    c.execute("INSERT INTO batches(facility_id,medicine_id,batch_no,qty,expiry) VALUES(?,?,?,?,?)", (f, mid, f"{abbr}-{chr(65 + j)}{i}", q, (today + dt.timedelta(days=d)).isoformat()))
            g = rng.uniform(-0.004, 0.012)  # slow demand trend
            for k in range(30, 0, -1):
                v = use[j] * (1 - g * k) * (1 + 0.12 * math.sin(2 * math.pi * k / 7)) * rng.gauss(1, 0.12)
                c.execute("INSERT INTO consumption VALUES(?,?,?,?)", (f, mid, (today - dt.timedelta(days=k)).isoformat(), round(max(0, v), 2)))


def init():
    with get() as c:
        c.executescript(SCHEMA)
        stale = c.execute("PRAGMA user_version").fetchone()[0] < SEED_VERSION
        for city in FAC:
            if stale or not c.execute("SELECT 1 FROM facilities WHERE city=?", (city,)).fetchone():
                seed_city(c, city)
        c.execute(f"PRAGMA user_version={SEED_VERSION}")