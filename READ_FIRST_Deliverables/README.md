# Zycus Project Health Reporting Agent

> **Assignment submission for AI Engineer Intern — Zycus Professional Services**

A production-grade multi-agent system that ingests Excel project plans, computes RAG (Red/Amber/Green) health scores, generates Groq LLM-powered narratives, and delivers a business-grade executive PowerPoint presentation — fully automated on a configurable weekly schedule.

---

## Quick Start — One Command

```bash
# 1. Navigate to the project folder
cd "e:\Job\Zycus\Project health Report"

# 2. Activate the virtual environment
.venv\Scripts\activate

# 3. Start everything
python app.py
```

Both servers launch automatically:

| Service | URL |
|---|---|
| **Dashboard** | http://localhost:8501 |
| **API / Swagger** | http://localhost:8080/docs |
| **Login** | admin / Admin@123 |

Press `Ctrl+C` to stop both servers.

---

## What the System Does (Assignment Mapping)

### Phase 1 — RAG Methodology
Defined in `READ_FIRST_Deliverables/RAG_METHODOLOGY.md`. Covers:
- **Schedule Slippage** — baseline vs actual finish date variance
- **Task Completion Rate** — weighted average `% Complete` across all tasks
- **Blocker / Risk Count** — non-empty blocker/comment fields
- **Stakeholder Sentiment** — NLP scoring of comment text (positive vs negative keywords)
- **Timeline Trajectory** — IMPROVING / STABLE / DETERIORATING from velocity trend
- **Composite rule:** Most pessimistic signal wins (any RED dimension → overall RED)

### Phase 2 — AI Agent
Pipeline: `DataExtractionAgent → RAGScoringAgent → ReasoningAgent → VerificationAgent`

1. **Reads project plan** — `backend/agents/parsers.py` opens any `.xlsx`, handles hidden columns, merged headers, `#UNPARSEABLE` values, and missing dates with a 5-step fallback chain
2. **Determines RAG status** — `backend/agents/analytics.py` scores all dimensions with thresholds from `config.py`
3. **Plain-English reasoning** — `backend/agents/reasoning.py` calls Groq `llama-3.1-8b-instant` to generate a structured `## HEALTH SUMMARY` + `## KEY FINDINGS & RECOMMENDATIONS` narrative
4. **Handles messy data** — every fallback is logged to `imputation_log`; confidence score reflects data quality

**Bonus — Weekly Schedule:** `backend/utils/scheduler.py` uses APScheduler to auto-trigger the full pipeline for all registered projects on a configurable interval (default: 60 minutes, set via `SCHEDULER_INTERVAL_MINUTES` in `.env`).

### Phase 3 — Monthly Executive Presentation
`backend/utils/pptx_generator.py` generates a **9-slide business-grade `.pptx`** file:

| Slide | Content |
|---|---|
| 1 | Title — project name, manager, phase, date, RAG badge |
| 2 | Executive Summary — LLM narrative + 4 KPI cards |
| 3 | KPI Dashboard — 8 metrics, sentiment bar, blocker list |
| 4 | Project Trajectory — Planned vs Actual S-curve line chart |
| 5 | Schedule Performance — bar chart, key schedule metrics |
| 6 | Risk Register — blocker table with category/priority classification |
| 7 | **Portfolio Overview & Cross-Project Trends** — RAG counts, comparison table, dynamic trend bullets |
| 8 | Strategic Recommendations — 5 prioritised actions with IMMEDIATE/SHORT-TERM labels |
| 9 | Appendix — 17 detailed metrics |

The Portfolio slide explicitly surfaces **cross-project trends**: which projects are deteriorating, portfolio-wide average delay, total tasks behind schedule, and best-practice patterns to share.

---

## `.env` Setup

```
GROQ_API_KEY=<your-groq-key>
GROQ_API_KEY_BACKUP=<backup-groq-key>
MONGODB_ATLAS_URI=<your-atlas-uri>
MONGODB_DB_NAME=zycus_health
DATA_DIR=data
FAISS_INDEX_PATH=vector_store/faiss_index
SCHEDULER_INTERVAL_MINUTES=60
APP_HOST=0.0.0.0
APP_PORT=8080
GROQ_MODEL_NAME=llama-3.1-8b-instant
JWT_SECRET_KEY=<your-secret>
```

---

## Directory Layout

```
.
├── app.py                          # Single entry point — starts both servers
├── backend/
│   ├── agents/
│   │   ├── parsers.py              # DataExtractionAgent (Excel → ProjectData)
│   │   ├── analytics.py            # RAGScoringAgent + all @tool functions
│   │   ├── reasoning.py            # ReasoningAgent (Groq LLM narrative)
│   │   ├── verification.py         # VerificationAgent (cross-checks LLM output)
│   │   └── supervisor.py           # SupervisorAgent (LCEL pipeline orchestrator)
│   ├── routers/
│   │   ├── auth.py                 # /auth/register, /token, /me
│   │   ├── report.py               # /report/trigger, /status, /result, /download
│   │   ├── projects.py             # /projects/upload, /register, /list
│   │   └── scheduler.py            # /scheduler/status
│   ├── utils/
│   │   ├── vector_store.py         # FAISS VectorStoreManager
│   │   ├── pptx_generator.py       # BusinessPPTXGenerator (9-slide .pptx)
│   │   ├── presentation.py         # Reveal.js HTML generator
│   │   ├── scheduler.py            # APScheduler weekly automation
│   │   └── templates/              # Jinja2 HTML template
│   ├── config.py                   # All settings (pydantic-settings)
│   ├── database.py                 # Motor async MongoDB client
│   ├── dependencies.py             # FastAPI shared JWT dependency
│   ├── main.py                     # FastAPI app factory + lifespan
│   └── models.py                   # Pydantic v2 data models
├── frontend/
│   ├── views/
│   │   ├── weekly.py               # Weekly health dashboard
│   │   ├── monthly.py              # Monthly portfolio + download
│   │   └── admin.py                # File upload + project management
│   ├── api_client.py               # Cached HTTP helpers
│   ├── auth.py                     # JWT login/logout
│   ├── config.py                   # BACKEND_URL config
│   └── main.py                     # Streamlit navigation shell
├── data/                           # Excel project files go here
├── vector_store/
│   └── outputs/                    # Generated .pptx and .html per project
├── READ_FIRST_Deliverables/
│   ├── RAG_METHODOLOGY.md          # Phase 1 deliverable
│   └── README.md                   # This file
├── backend/tests/                  # Unit tests (pytest)
├── tests/integration/              # End-to-end smoke test
├── .env                            # Secrets (gitignored)
└── requirements.txt
```

---

## Architecture

```mermaid
graph TD
    U[User / Admin] -->|drag-drop Excel| FE[Streamlit Dashboard]
    FE -->|HTTP + JWT Bearer| API[FastAPI :8080]
    API --> SUP[SupervisorAgent]
    SUP --> EXT[DataExtractionAgent\nExcelCleanerAgent]
    SUP --> RAG[RAGScoringAgent\nLangChain @tools]
    SUP --> RSN[ReasoningAgent\nGroq LLM]
    SUP --> VER[VerificationAgent]
    SUP --> DB[(MongoDB Atlas)]
    SUP --> PPTX[BusinessPPTXGenerator\n9-slide .pptx]
    RAG --> FAISS[(FAISS Vector Store)]
    API --> SCHED[APScheduler\nWeekly Auto-trigger]
    SCHED --> SUP
```

---

## How to Use

1. **Run:** `python app.py` → opens http://localhost:8501
2. **Login:** `admin` / `Admin@123`
3. **Admin page:** drag & drop your `.xlsx` file → fill Project ID → Upload & Register
4. **Weekly View:** select project → click **Generate Report** → view metrics, trajectory chart, narrative
5. **Monthly View:** select project → click **Download .pptx** → open in Microsoft PowerPoint

---

## Running Tests

```bash
# Unit tests
.venv\Scripts\python -m pytest backend/tests/ -v

# Integration smoke test
.venv\Scripts\python -m pytest tests/integration/smoke_test.py -v
```

---

## Design Decisions

| Decision | Rationale |
|---|---|
| **Groq `llama-3.1-8b-instant`** | Fast inference, ~10× fewer tokens than 70B, dual API key fallback prevents rate-limit failures |
| **pydantic-settings** | Zero hardcoding — all thresholds, prompts, model names overridable via `.env` |
| **Motor (async MongoDB)** | Non-blocking; pairs naturally with FastAPI's async event loop |
| **FAISS (local vector store)** | No extra API key; fully swappable — replace `vector_store.py` with Pinecone |
| **APScheduler AsyncIOScheduler** | Native async; wired into FastAPI lifespan for clean start/stop |
| **python-pptx** | Native `.pptx` generation — no LibreOffice or cloud dependency |
| **ExcelCleanerAgent** | Pre-processes hidden columns, merged headers, whitespace — handles real-world messy data |
| **VerificationAgent** | Cross-checks LLM narrative against computed metrics; strips raw data leaks |
| **Dual Groq keys** | Primary + backup key — automatic failover on rate-limit |

---

## Sample Outputs

All sample weekly outputs are pre-generated and available in `vector_store/outputs/`:

```
vector_store/outputs/
├── plan_b/
│   ├── presentation.pptx    ← executive PowerPoint (9 slides)
│   ├── presentation.html    ← Reveal.js web version
│   └── presentation.json    ← structured slide data
└── sp_project/
    ├── presentation.pptx
    ├── presentation.html
    └── presentation.json
```

---

## Known Limitations

- Python 3.9 on Windows: `bcrypt 5.x` DLL issue — pinned to 4.0.1 (non-functional impact)
- FAISS is in-process — not suitable for multi-worker deployments
- Trajectory chart requires ≥3 tasks with distinct dates; shows informational note otherwise
- Monthly RAG history shows the latest report only (multi-point history requires time-series Atlas queries)
