# MediNexus 💊

**AI-Powered Medicine Supply Chain Intelligence Platform**
*Smarter Medicine Distribution. Less Waste. Better Healthcare.*

## 🔗 Links

- **Live Website (Render):** https://medinexus-project.onrender.com/
- **API Docs (live):** https://medinexus-project.onrender.com/docs
- **GitHub Repository:** https://github.com/ShagunBhardwaj12-hub/MediNexus-AI


## 🎯 Problem Statement

**Last-Mile Healthcare Crisis (PromptWars).** Healthcare facilities often face two problems at once: medicine shortages at one location and excess stock at another. Poor visibility, weak demand planning, and slow redistribution lead to stockouts, unnecessary procurement, and expired medicines.

MediNexus is an intelligent healthcare supply chain platform that improves medicine availability, prevents stockouts, reduces expiry-related wastage, and optimizes medicine distribution across healthcare facilities. **A human always approves transfers before stock moves.**

It combines inventory management, demand forecasting, expiry risk analysis, smart redistribution, procurement recommendations, analytics, and an AI assistant (NexusAI, powered by Google Gemini) in one platform.

## 🚀 What MediNexus Answers

- Which medicines are running low?
- Which medicines are at risk of expiring?
- Where is excess inventory available?
- Where should medicines be redistributed?
- What medicines may be needed in the future?
- What actions reduce supply-chain risk and wastage?

## 🧭 Chosen Vertical
Healthcare supply chain: **The Last-Mile Healthcare Crisis**. The platform acts as a smart assistant for pharmacists and hospital supply managers who must prevent medicine stockouts across facilities.

## 🧠 Approach and Logic
1. Read stock, daily consumption, supplier lead time and expiry for every facility.
2. Forecast demand and compare stock cover with lead time to rate risk (Healthy, High, Critical).
3. Find surplus at one facility and shortage at another, then propose a transfer after safety checks.
4. If no safe donor exists, recommend a purchase order (lead time plus 30 days of use).
5. A human approves every transfer. The server re-validates it before stock moves.

## ⚙️ How the Solution Works
Frontend (HTML, CSS, JavaScript) calls the FastAPI backend. The backend reads SQLite data, runs the forecasting and redistribution logic in `engine.py`, and NexusAI (Gemini) answers questions from live data. If the backend or AI is unavailable, the app falls back to offline demo mode and a rules engine.

## 📌 Assumptions
- All data is simulated demo data, not real hospital records.
- Daily consumption is estimated from the last 30 days of history.
- Supplier lead times are fixed per medicine.
- Transfers happen only between facilities in the same city.
- The platform supports decisions and is not a medical system.


## 🧪 Challenge Example (A / B / C)

| Medicine | Facility A | Facility B | Facility C |
|---|---|---|---|
| Medicine X | **5 units** | 100 units | 20 units |
| Medicine Y | 80 units | 10 units | 15 units |
| Medicine Z | 20 units | 15 units | 120 units |

- Facility A may run out of Medicine X in about 4 days.
- Facility B has more Medicine X than it needs, and some of it may expire unused.
- **MediNexus proposes a transfer from B to A**, checks safety rules, and waits for human approval.

This example runs live from the **Challenge Demo** option on the website.


## 🖼️ Screenshots

### 1. Home
<img width="1344" height="590" alt="MediNexus home page" src="https://github.com/user-attachments/assets/0b787592-11fe-4882-bc24-c307437a0257" />

### 2. The Problem and Challenge
<img width="1108" height="581" alt="Real-world problem and challenge" src="https://github.com/user-attachments/assets/ce3db4bd-d468-4dc8-a066-2fd3a733e856" />

### 3. Realistic Example: Facility B → Facility A
<img width="1350" height="590" alt="A/B/C challenge example" src="https://github.com/user-attachments/assets/9551da17-e173-4076-8f2c-a7450aa0743c" />

### 4. Dashboard: KPIs, stockout forecast, AI recommendations
<img width="1344" height="581" alt="Dashboard" src="https://github.com/user-attachments/assets/3a8c42c1-07ca-4223-b973-cf4d3dc3c841" />

### 5. Stockout Prediction
<img width="1344" height="581" alt="Stockout Prediction" src="https://github.com/user-attachments/assets/2787d29f-41b0-423c-b3f1-40b10c2b6ff9" />

### 6. Expiry Management
<img width="1348" height="581" alt="Expiry Management" src="https://github.com/user-attachments/assets/f7314f99-c662-4af5-be4d-965d6f8794c3" />

### 7. What-if Simulation (+30% demand, 3-day supplier delay)
<img width="1345" height="581" alt="What-if Simulation" src="https://github.com/user-attachments/assets/c29b440d-2192-41fb-b2f1-0d0f83f649c4" />

### 8. AI Decision Intelligence
<img width="1343" height="581" alt="AI Decision Intelligence" src="https://github.com/user-attachments/assets/573fa5f1-7d3d-4b30-a1c1-0c2ef184946f" />

### 9. Smart Redistribution (human approval with safety checks)
<img width="1340" height="581" alt="Smart Redistribution" src="https://github.com/user-attachments/assets/b064c192-4911-4422-a7af-6e9861a31fae" />

## 🤖 Where AI Is Used

| Feature | How it works |
|---|---|
| NexusAI assistant | Google Gemini answers using live MediNexus data |
| Fallback | A built-in rules engine answers if Gemini is unavailable |
| Forecast, risk, expiry, transfers | Rules-based logic in `engine.py`, explained in AI Decision Intelligence |
| Human approval | AI only recommends. Staff approve every transfer |


## ✨ Key Features

### 1. Smart Inventory Management
- Facility-wise stock visibility for each city
- Editable stock with live updates across charts and alerts
- Days-of-cover calculations
- Detection of low-stock and surplus medicines

### 2. Stockout Prediction
- Forecasts days of stock left using daily consumption
- Compares stock cover with supplier lead time
- Risk levels: Healthy, High, Critical

### 3. Expiry Management
- Batch-level expiry tracking
- Estimates units that will not be used before expiry
- Value at risk and suggested actions

### 4. Smart Redistribution
- Finds surplus stock at one facility and shortage at another
- Generates transfer proposals with a human approval step
- Transfers are re-validated on the server before stock moves

### 5. Procurement Intelligence
- Order quantities based on lead time plus 30 days of use
- Estimated cost and purchase order status

### 6. AI Decision Intelligence and What-if Simulation
- Explains why a medicine is at risk and what to do
- Simulates demand increase and supplier delay

### 7. Patient Management
- Register patients, tests, and payments
- Medicine given to a patient reduces facility stock
- Patient records stay in the browser only, so no personal data is stored on the server

### 8. NexusAI Assistant
- Ask about stock, expiry, transfers, forecasts, and facility comparison
- Answers are generated by Gemini from live MediNexus data
- Falls back to a built-in rules engine if the AI service is unavailable

### 9. Analytics and Audit Trail
- Inventory value, healthy-stock ratio, days of cover
- CSV report download
- Audit log of stock updates, transfers, and logins

## 🖥️ Platform Modules

| Module | Purpose |
|---|---|
| Dashboard | Overall supply-chain overview |
| Alerts | Shortage and expiry alerts |
| Medicine Inventory | Stock monitoring and editing |
| Stockout Prediction | Future demand and stock-out dates |
| Expiry Management | Batch expiry risk |
| Smart Redistribution | Transfer recommendations and approval |
| AI Decision Intelligence | Risk reasons and actions |
| What-if Simulation | Demand and delay scenarios |
| Procurement | Replenishment planning |
| Audit and Transfers | Activity tracking |
| Analytics and Reports | Performance and CSV export |
| Patients | Patient and payment records |
| NexusAI | AI assistant chat |

## 🛠️ Technology Stack

- **Frontend:** HTML5, CSS3, JavaScript, responsive dashboard, SVG charts (light theme by default)
- **Backend:** Python, FastAPI, Pydantic, REST API
- **Database:** SQLite (facilities, medicines, batches, transfers, users, audit log)
- **AI:** Google Gemini (`google-genai`) with a rules-engine fallback
- **Deployment:** Render

## 📁 Project Structure

```
MediNexus-/
├── medinexus-app/
│   ├── index.html          # Frontend (dashboard and all modules)
│   ├── script.css          # Stylesheet
│   ├── backend/
│   │   ├── main.py         # FastAPI app, API routes, NexusAI
│   │   ├── db.py           # Schema, seed data, audit logging
│   │   ├── engine.py       # Forecast, expiry, transfer, procurement logic
│   │   ├── requirements.txt
│   │   └── test_api.py     # API tests
│   └── README.md
├── .gitignore
└── README.md
```

## ⚙️ Installation and Setup

**Prerequisites:** Python 3.10 or later, pip, and a modern web browser.

### Step 1: Clone the repository

```bash
git clone https://github.com/shagunbhardwaj12-hub/MediNexus-.git
cd MediNexus-/medinexus-app/backend
```

### Step 2: Create a virtual environment

Windows:

```bash
python -m venv venv
venv\Scripts\activate
```

Linux / macOS:

```bash
python3 -m venv venv
source venv/bin/activate
```

### Step 3: Install dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Set environment variables (optional, for AI answers)

Get a free key from Google AI Studio and set it.

Windows (PowerShell):

```powershell
$env:GEMINI_API_KEY="your_api_key_here"
```

Linux / macOS:

```bash
export GEMINI_API_KEY="your_api_key_here"
```

| Variable | Required | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | Optional | Enables Gemini answers in NexusAI |
| `GEMINI_MODEL` | Optional | Gemini model name (the default is set in `main.py`) |

Without a key, NexusAI still works using the built-in rules engine.

### Step 5: Start the server

```bash
uvicorn main:app --reload
```

### Step 6: Open MediNexus and Start testing 

After starting the server, open the URL shown in the terminal
(usually http://127.0.0.1:8000).


## 🧪 Running Tests

From the `backend` folder:

```bash
pip install pytest
pytest test_api.py
```

## ☁️ Deploying on Render

1. Create a new **Web Service** from this GitHub repo.
2. Set **Root Directory** to `medinexus-app/backend`.
3. Build command: `pip install -r requirements.txt`
4. Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
5. Under **Environment**, add `GEMINI_API_KEY` (and optionally `GEMINI_MODEL`).
6. Deploy. Open `/api/health` and check that `"ai": true`.

## 🔗 Backend API

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health` | GET | Health check and AI status |
| `/api/inventory` | GET | Stock, daily use, and expiry per medicine |
| `/api/stock` | POST | Set stock for a medicine at a facility |
| `/api/forecast` | GET | Demand forecast and stock-out risk |
| `/api/expiry` | GET | Batch-level expiry risk |
| `/api/transfers/proposals` | GET | Suggested transfers |
| `/api/transfers/approve` | POST | Approve a transfer (human approval) |
| `/api/transfers` | GET | Latest transfers |
| `/api/insights` | GET | Intelligence insights |
| `/api/simulate` | POST | What-if simulation |
| `/api/audit` | GET | Latest audit log entries |
| `/api/login` | POST | Demo login profile |
| `/api/chat` | POST | NexusAI assistant |
| `/api/reset` | POST | Reset demo data for a city |

Full request and response schemas are at `/docs` while the server is running.

## 🧠 How MediNexus Works

```
Healthcare Facilities
        ↓
  Inventory Data
        ↓
  Demand Analysis
        ↓
 Forecasting Engine
        ↓
 Risk and Expiry Analysis
        ↓
 Redistribution Engine (human approval)
        ↓
 Procurement Recommendations
        ↓
 NexusAI explains and answers questions
        ↓
 Better Medicine Availability
```

## 🌍 Expected Impact

- Fewer medicine stockouts
- Less expiry-related wastage
- Better use of existing inventory
- Fewer unnecessary purchases
- Better coordination between facilities
- Faster, data-driven decisions

*Impact figures come from demo data and should be validated with real operational data before being treated as measured results.*

## 🔐 Security and Data Considerations

- The API key is read from an environment variable on the server and is never in frontend code or in the repository
- `.env` files are excluded through `.gitignore`
- Request inputs have size and range limits on the server
- Transfers are re-validated on the server before stock moves
- Emails are never written to the audit log
- Patient records stay in the browser and are not stored on the server
- Real deployments need proper authentication and role-based access

## ⚠️ Project Status

MediNexus is a demonstration and development project. It uses demo and simulated data and is not a certified medical system. It must not be the sole basis for real-world clinical or medicine distribution decisions without validation, security controls, and testing.

## 🔮 Future Enhancements

- Machine-learning demand forecasting
- Multi-hospital network integration
- Real-time inventory sync
- QR and barcode medicine tracking
- Role-based authentication
- Geographic redistribution optimization
- Integration with hospital management systems
- Scalable cloud database

## 👩‍💻 Author

**Shagun Bhardwaj**
GitHub: [shagunbhardwaj12-hub](https://github.com/shagunbhardwaj12-hub)

*MediNexus: Smarter Medicine Distribution. Less Waste. Better Healthcare.* 
