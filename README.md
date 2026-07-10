# Zycus Project Health Reporting Agent
### AI Engineer Intern — Technical Assignment Submission

---

## Overview

An end-to-end AI-powered system that **automatically reads Excel project plans, computes RAG (Red/Amber/Green) health scores, generates plain-English executive narratives via a Groq LLM, and produces business-grade PowerPoint presentations** — all on a configurable weekly automated schedule.

Built to eliminate the need for Project Managers to manually report health status every week.

---

## How to Run

### Prerequisites
- Python 3.9+
- `.env` file in the project root (already configured)

### One-command start

```bash
cd "e:\Job\Zycus\Project health Report"
.venv\Scripts\activate
python app.py
```

| Service | URL |
|---|---|
| **Dashboard** | http://localhost:8501 |
| **REST API / Swagger** | http://localhost:8080/docs |

**Press `Ctrl+C` to stop both servers.**

### Default Login
| Account | Password | Role |
|---|---|---|
| `admin` | `Admin@123` | Admin (full access) |
| `employee1` | `Employee@123` | Viewer (read-only) |

---

## Deliverables

| Deliverable | Location |
|---|---|
| **Phase 1 — RAG Methodology (1 page)** | `READ_FIRST_Deliverables/RAG_METHODOLOGY.md` |
| **Phase 2 — Working AI Agent** | `backend/agents/` (4 agents) |
| **Sample weekly outputs** | `vector_store/outputs/plan_b/` and `vector_store/outputs/sp_project/` |
| **Phase 3 — Monthly Presentation (.pptx)** | Generated via Monthly View → Download |
| **README + Design Decisions** | This file |

---

## Phase 1 — RAG Framework

See `READ_FIRST_Deliverables/RAG_METHODOLOGY.md` for the full one-page methodology.

**Summary — 5 signals mapped to RAG:**

| Signal | Data Source | RED | AMBER | GREEN |
|---|---|---|---|---|
| Schedule Slippage | `baseline_finish` vs `actual_finish` | > 14 days | 6-14 days | ≤ 5 days |
| Budget Burn (velocity deficit) | Actual % vs expected % by timeline position | < -10% | -5% to -10% | ≥ -5% |
| Milestone Health | Average `% Complete` across all tasks | < 70% | 70-89% | ≥ 90% |
| Blockers | Non-empty blocker/comment fields | ≥ 3 | 1-2 | 0 |
| Stakeholder Sentiment | NLP keyword scoring of comments | score < 0.4 | 0.4-0.6 | > 0.6 |

**Composite rule: Most pessimistic signal wins** — one RED dimension makes the overall status RED.

---

## Phase 2 — AI Agent

### Pipeline
```
Excel File
    ↓
DataExtractionAgent     → handles hidden columns, merged headers, #UNPARSEABLE, missing dates
    ↓
RAGScoringAgent         → scores all 5 dimensions, computes composite RAG
    ↓
ReasoningAgent          → Groq LLM generates ## HEALTH SUMMARY + ## KEY FINDINGS narrative
    ↓
VerificationAgent       → cross-checks LLM numbers against computed metrics
    ↓
MongoDB Atlas           → persists HealthReport document
    ↓
BusinessPPTXGenerator   → generates 9-slide executive .pptx
```

### Handling Incomplete / Messy Data
- **Hidden/merged Excel columns** — `ExcelCleanerAgent` detects and logs them; values are still read
- **`#UNPARSEABLE` cells** — 5-step fallback: delta columns → parent row → sibling average → None
- **Missing dates** — partial data still scores; missing fields set to `None` with `data_quality="fallback"`
- **Confidence score** — auto-reduced when fallback data is present (range: 0.30–1.00)
- **Imputation log** — every fallback is recorded and surfaced in the dashboard

### Bonus — Weekly Automation
`backend/utils/scheduler.py` uses APScheduler (`AsyncIOScheduler`) wired into FastAPI's lifespan. Interval configurable via `SCHEDULER_INTERVAL_MINUTES` in `.env` (default: 60 minutes). Auto-triggers the full pipeline for all registered projects and logs results to MongoDB.

---

## Phase 3 — Monthly Executive Presentation

Two presentation types available from the **Monthly View**:

### 1. Portfolio Synthesis (Cross-Project Trends)
**"Download Portfolio Synthesis"** → `vector_store/outputs/portfolio/portfolio_synthesis.pptx`

7-slide presentation covering **all projects combined**:

| Slide | Content |
|---|---|
| 1 | Title — portfolio RAG summary counts |
| 2 | Health Scorecard — all projects in one table |
| 3 | **Cross-Project Trend Analysis** — dynamically generated bullets |
| 4 | Schedule & Velocity Comparison — bar charts across all projects |
| 5 | Emerging Risks & Common Blockers — aggregated risk heat map |
| 6 | Strategic Recommendations — CRITICAL/IMMEDIATE/SHORT-TERM priorities |
| 7 | Appendix — full metrics per project |

Trend bullets are **data-driven**, not hardcoded. They detect: portfolio-wide RED status, deteriorating velocity patterns, approval bottlenecks common across projects, average delay trends, and best-practice projects to emulate.

### 2. Individual Project Presentation
**"Download .pptx"** → `vector_store/outputs/{project_id}/presentation.pptx`

9-slide per-project report: Title → Executive Summary → KPI Dashboard → Trajectory Chart → Schedule Performance → Risk Register → Portfolio Context → Strategic Recommendations → Appendix

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                 Streamlit Dashboard                  │
│   Weekly View │ Monthly View │ Admin                 │
└───────────────────┬─────────────────────────────────┘
                    │ HTTP + JWT Bearer Token
┌───────────────────▼─────────────────────────────────┐
│              FastAPI Backend (:8080)                 │
│  /auth  /projects  /report  /scheduler              │
└───────────────────┬─────────────────────────────────┘
                    │
         ┌──────────▼──────────┐
         │   SupervisorAgent   │
         └──┬──┬──┬──┬─────────┘
            │  │  │  │
   ┌────────▼┐ │  │  └─────────────────┐
   │DataExtr.│ │  └──────────────┐     │
   │Agent    │ │                 │     │
   └────┬────┘ │           ┌────▼───┐  │
        │    ┌─▼────────┐  │Verific.│  │
   ┌────▼──┐ │Reasoning │  │Agent   │  │
   │RAGScore│ │Agent     │  └────┬───┘  │
   │Agent  │ │(Groq LLM)│       │      │
   └────┬──┘ └────┬─────┘       │      │
        │         │              │      │
        └────┬────┘              │      │
             │         ┌─────────▼──┐   │
        ┌────▼──────┐  │  MongoDB   │   │
        │  FAISS    │  │  Atlas     │   │
        │  Vector   │  └────────────┘   │
        │  Store    │                   │
        └───────────┘        ┌──────────▼─────┐
                             │ BusinessPPTX   │
                             │ Generator      │
                             └────────────────┘
```

---

## Design Decisions

| Decision | Rationale |
|---|---|
| **Groq `llama-3.1-8b-instant`** | 10× fewer tokens than 70B, same quality for structured output; dual key failover prevents rate-limit failures |
| **LangChain `@tool` decorators** | Each scoring function independently testable; MCP-compatible pattern |
| **pydantic-settings** | Zero hardcoding — every threshold, model name, prompt overridable via `.env` with no code changes |
| **Motor async MongoDB** | Non-blocking; native integration with FastAPI's async event loop |
| **FAISS local vector store** | No extra API key; fully swappable with Pinecone by replacing one file |
| **python-pptx** | Native `.pptx` — opens in PowerPoint without conversion; no cloud dependencies |
| **ExcelCleanerAgent** | Handles real-world messy Excel: hidden columns, merged headers, `#UNPARSEABLE` formula errors |
| **VerificationAgent** | LLM output cross-checked against computed metrics; prevents hallucinated numbers reaching VP |
| **APScheduler in FastAPI lifespan** | Clean start/stop with no orphan threads; configurable interval |
| **Role-based access** | Admin creates/manages users; viewers access reports but not admin functions |
| **Persistent httpx client** | Connection pooling reduces API call latency by 3-5× on repeated requests |

---

## User Management

Admins can create, activate, deactivate, and permanently delete users from the **Admin panel**.

```
Admin Panel → User Management → Create New User
  Username: john_doe
  Password: ****
  Role: viewer (read-only) or admin (full access)
```

All newly created users are **active by default** and can login immediately.

---

## Directory Structure

```
.
├── app.py                      ← Single command to start everything
├── backend/
│   ├── agents/
│   │   ├── parsers.py          ← Excel → ProjectData (hidden cols, #UNPARSEABLE)
│   │   ├── analytics.py        ← RAG scoring + all 5 metrics
│   │   ├── reasoning.py        ← Groq LLM narrative generator
│   │   ├── verification.py     ← Cross-checks LLM vs computed metrics
│   │   └── supervisor.py       ← Pipeline orchestrator
│   ├── routers/
│   │   ├── auth.py             ← JWT auth + admin user management
│   │   ├── report.py           ← Report trigger/status/download endpoints
│   │   └── projects.py         ← File upload + project registration
│   ├── utils/
│   │   ├── pptx_generator.py   ← 9-slide business .pptx
│   │   ├── portfolio_pptx.py   ← 7-slide cross-project synthesis
│   │   ├── scheduler.py        ← APScheduler weekly automation
│   │   └── vector_store.py     ← FAISS embeddings
│   ├── config.py               ← All settings (pydantic-settings, .env-driven)
│   ├── models.py               ← Pydantic v2 data models
│   └── main.py                 ← FastAPI app factory
├── frontend/
│   ├── views/
│   │   ├── weekly.py           ← Weekly health dashboard
│   │   ├── monthly.py          ← Portfolio view + downloads
│   │   └── admin.py            ← File upload + user management
│   ├── api_client.py           ← Cached HTTP helpers (connection pooling)
│   └── main.py                 ← Streamlit navigation
├── data/
│   ├── Plan_b_Project Plan B.xlsx     ← Sample project 1
│   └── s2p_project_S2P Project.xlsx   ← Sample project 2
├── vector_store/outputs/
│   ├── plan_b/presentation.pptx       ← Sample weekly output 1
│   ├── sp_project/presentation.pptx   ← Sample weekly output 2
│   └── portfolio/portfolio_synthesis.pptx  ← Monthly synthesis
├── READ_FIRST_Deliverables/
│   ├── RAG_METHODOLOGY.md      ← Phase 1 deliverable
│   └── README.md               ← Full documentation
├── .env                        ← API keys and config
└── requirements.txt
```

---

## Running Tests

```bash
.venv\Scripts\activate
python -m pytest backend/tests/ -v
python -m pytest tests/integration/smoke_test.py -v
```

---

*Submitted by: [Your Name] | Assignment: Project Health Reporting Agent | Zycus AI Engineer Intern*
