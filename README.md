# OpsPulse AI — Operations & CRM Command Center

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Persistent_DB-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![TailwindCSS](https://img.shields.io/badge/Tailwind_CSS-Modern_UI-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)
![Bilingual](https://img.shields.io/badge/UI_%26_Copilot-EN_%2F_ES-6366F1?style=for-the-badge)

> **Full-Stack B2B Operations & CRM Platform** built with **Python (FastAPI + SQLite)** and a zero-friction SaaS interface. Engineered to help remote operations teams prioritize high-value pipelines, detect SLA bottlenecks in real time, and automate bilingual client follow-ups.

---

## Live Demo & API Docs

* **Live Web App:** `https://tu-app-opspulse.onrender.com` *(Replace with your Render URL after deploying)*
* **Interactive API Documentation (Swagger UI):** `https://tu-app-opspulse.onrender.com/docs`

> **Zero-Friction Evaluation:** No sign-up wall. The app ships with pre-loaded international B2B demo operations so reviewers can test drag-and-drop workflows, SLA triggers, CSV exports, and the AI Copilot in under 15 seconds.

---

## The Business Problem Solved

Remote agencies, startups, and client-delivery teams frequently lose revenue due to:
1. **Invisible Bottlenecks:** High-value deals or active client onboardings stalling for days without anyone noticing.
2. **Poor Prioritization:** Teams treating a $5,000 cold lead with the same urgency as a $40,000 contract stuck in negotiation.
3. **Manual Follow-up Friction:** Operations specialists spending hours drafting status summaries and bilingual follow-up emails.

**OpsPulse AI** solves this by combining a clean Kanban CRM workspace with a **deterministic Python scoring engine** and a **bilingual operational copilot**.

---

## Key Features

* **Deterministic Lead Scoring Engine (Python):** Automatically evaluates every operation from `0` to `100` using deal value, pipeline stage progression, activity freshness, and SLA decay penalties.
* **Automated SLA Bottleneck Radar:** Flags stalled non-closed operations (`warning` at $>4$ days inactive, `critical` at $>7$ days inactive) and recalculates global Operational Health (%) in real time.
* **Interactive Kanban & Live KPIs:** Drag-and-drop pipeline management (`New Lead` -> `Negotiation` -> `Active Ops` -> `Closed Won`) synced directly to SQLite via REST API.
* **Bilingual Operational Copilot (EN / ES):** Analyzes deal context, identifies the next best action, and drafts tailored follow-up emails in *Executive*, *Consultative*, or *Urgent* tones. Supports optional **Gemini API** integration with a 100% available local Python rule-engine fallback.
* **One-Click Streaming CSV Export:** Generates UTF-8 BOM-encoded executive reports directly from Python (`StreamingResponse`) ready for Excel or BI tools.
* **Full EN / ES Interface & Dark/Light Mode:** Instant UI language switching designed for global remote teams.

---

## System Architecture

```text
+-------------------------------------------------------------------+
|               Frontend SaaS UI (opspulse_ai.html)                 |
|  Kanban Board | Live KPIs | Bilingual EN/ES | AI Copilot Drawer   |
+---------------------------------+---------------------------------+
                                  | REST API (JSON / Fetch)
                                  v
+-------------------------------------------------------------------+
|                   Python Backend (main.py)                        |
|  FastAPI + Pydantic Validation + Automatic Swagger UI (/docs)     |
|                                                                   |
|  +-----------------------+    +--------------------------------+  |
|  |   ScoringEngine       |    |   CopilotEngine (EN/ES)        |  |
|  | - Value Weight (0-45) |    | - Gemini API (Optional Env)    |  |
|  | - Stage Weight (15-40)|    | - Autonomous Python Fallback   |  |
|  | - SLA Risk Penalty    |    +--------------------------------+  |
|  +-----------------------+                                        |
+---------------------------------+---------------------------------+
                                  | Parameterized SQL Queries
                                  v
+-------------------------------------------------------------------+
|                SQLite Database (opspulse.db)                      |
|   Persistent Operations Table + Auto-Seeding on First Startup     |
+-------------------------------------------------------------------+
```

### Lead Scoring Formula

Each operation receives a priority score bounded between $5$ and $100$:

$$\text{Score} = \text{clamp}\big(W_{\text{value}} + W_{\text{stage}} + B_{\text{freshness}} - P_{\text{SLA}},\; 5,\; 100\big)$$

* **$W_{\text{value}}$ (0–45 pts):** Proportional to estimated USD value (capped at $\$45,000$).
* **$W_{\text{stage}}$ (15–40 pts):** `lead` ($15$), `negotiation` ($28$), `active` ($36$), `closed` ($40$).
* **$B_{\text{freshness}}$ (0–15 pts):** Decays by $2$ points per inactive day on open operations.
* **$P_{\text{SLA}}$:** Applies an escalating penalty once inactivity exceeds $4$ days (`warning`) or $7$ days (`critical`).

---

## REST API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Service health check and database status |
| `GET` | `/api/v1/operations` | Fetch evaluated operations, live KPIs, and optional filters (`stage`, `only_risk`, `search`) |
| `POST` | `/api/v1/operations` | Create a new operation with strict Pydantic validation |
| `PATCH` | `/api/v1/operations/{op_id}` | Partially update stage, inactivity days, value, or notes and recalculate score |
| `DELETE` | `/api/v1/operations/{op_id}` | Remove an operation from SQLite |
| `POST` | `/api/v1/operations/reset` | Restore the 7 international demo operations |
| `POST` | `/api/v1/copilot/analyze` | Generate bilingual executive summary, next action, and email draft |
| `GET` | `/api/v1/reports/export.csv` | Stream a downloadable UTF-8 CSV operational report |

---

## Quick Start (Local Development)

### 1. Clone the repository
```bash
git clone https://github.com/TU-USUARIO/opspulse-ai.git
cd opspulse-ai
```

### 2. Create a virtual environment & install dependencies
```bash
python -m venv venv

# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

pip install -r requirements.txt
```

### 3. Run the FastAPI server
```bash
uvicorn main:app --reload
```

### 4. Open in your browser
* **Web Application:** `http://localhost:8000`
* **Swagger API Docs:** `http://localhost:8000/docs`

*(Optional)* To activate Gemini AI inside the Copilot endpoint, set the environment variable before starting the server:
```bash
# Windows (PowerShell):
$env:GEMINI_API_KEY="your_api_key_here"
# macOS / Linux:
export GEMINI_API_KEY="your_api_key_here"
```

---

## Project Structure

```text
opspulse-ai/
├── main.py              # FastAPI backend, ScoringEngine, SQLite manager, Copilot & CSV export
├── opspulse_ai.html     # Responsive SaaS Frontend (auto-connects to FastAPI backend)
├── requirements.txt     # Python dependencies
└── README.md            # Project documentation & architecture case study
```

---

## Author

**Alejandro Arcila** — Systems Engineering Student & Bilingual Operations / Python Developer
* **LinkedIn:** `https://linkedin.com/in/tu-perfil`
* **Email:** `aarcillabolivar@gmail.com`