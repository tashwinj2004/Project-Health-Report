# Project Health Reporting Agent — Design Overview

**Zycus AI Engineer Intern Assignment | Tashwin Jain**

---

## What It Does

This system takes an Excel project plan as input and automatically produces:

- A **RAG health score** (Red / Amber / Green) for the project
- A **plain-English executive narrative** written by an LLM
- A **business-grade PowerPoint deck** with charts, metrics, and an EVM S-Curve
- A **Reveal.js HTML presentation** for browser-based viewing
- A **scheduled weekly pipeline** that repeats this automatically

No manual reporting. No dashboards to fill in. The PM uploads a file once; the system does the rest.

---

## Architecture & Design Decisions

### 1. Multi-Agent Pipeline (Why not a single script?)

The core processing is split into **four specialist agents**, coordinated by a `SupervisorAgent`:

| Agent | Role |
|---|---|
| `DataExtractionAgent` | Parses Excel files, imputes missing dates, flags data quality |
| `RAGScoringAgent` | Computes all metrics and assigns RED/AMBER/GREEN |
| `ReasoningAgent` | Calls Groq LLM to write the executive narrative |
| `VerificationAgent` | Checks the narrative for data leaks or contradictions |

**Why?** Each agent has a single responsibility. They can be tested, mocked, and swapped independently. Replacing Groq with another LLM, or changing the scoring thresholds, affects only one agent — not the whole system. This mirrors how real agentic systems are built for maintainability.

### 2. RAG Scoring Logic (Pessimistic wins)

Three independent signals are scored separately:

- **Schedule slippage** — worst single-task delay (days past baseline)
- **Task completion rate** — actual % vs expected % based on elapsed baseline time
- **Active blockers** — count of tasks with blocker comments

The final RAG color is the **most pessimistic** of the three. A project cannot be GREEN if any one signal is RED. All thresholds are configurable in `.env` — nothing is hardcoded.

### 3. LLM Choice: Groq + LLaMA 3.3-70B

Groq was chosen for **speed** (inference in ~1–2 seconds) and **zero hosting cost** during evaluation. The prompt is a structured template that injects all computed metrics and instructs the model to output a fixed format (`## HEALTH SUMMARY` + `## KEY FINDINGS`). Temperature is set to `0.3` to keep the output factual and consistent.

A **fallback narrative** is generated purely from computed metrics if the LLM call fails — so the pipeline never silently breaks.

### 4. EVM S-Curve & Donut Chart (PPTX)

The PowerPoint deck includes two analytical slides built from scratch:

- **EVM S-Curve**: Plots weekly Planned vs Actual completion using Earned Value logic. The "actual" curve is anchored to today's real completion rate and interpolates historical weeks using task start dates.
- **Task Status Donut**: Breaks down all tasks into Completed / In Progress / Not Started / On Hold, with colour coding matching the RAG system.

These are generated via `python-pptx` with no Excel or third-party chart tool — all layout, colour, and sizing is controlled programmatically.

### 5. Data Quality & Imputation

Real project Excel files are messy. The parser handles:

- Missing `%Complete` → imputed from sibling task averages
- Missing dates → inferred from adjacent rows
- Each imputed field is flagged with a `data_quality: "imputed"` marker
- All imputation decisions are logged in `imputation_log` and shown in the PPTX footer

The confidence score on the RAG result decreases proportionally with the number of imputed tasks, so stakeholders know when the report is built on sparse data.

### 6. Auth, Storage & Scheduling

- **FastAPI** backend with JWT authentication (register → login → upload)
- **MongoDB Atlas** stores user accounts, project metadata, and all health report history
- **APScheduler** re-runs the pipeline every N minutes (configurable) for registered projects
- **FAISS + sentence-transformers** provides a semantic vector store for RAG-style context retrieval on historical reports

---

## Tech Stack Summary

| Layer | Technology |
|---|---|
| Backend API | FastAPI + Pydantic v2 |
| Agent Framework | LangChain (LCEL, `@tool` decorators) |
| LLM | Groq (LLaMA 3.3-70B-Versatile) |
| Database | MongoDB Atlas (Motor async driver) |
| Vector Store | FAISS + sentence-transformers |
| Presentation | python-pptx + Reveal.js |
| Scheduler | APScheduler |
| Auth | JWT (python-jose) + bcrypt |
| Config | pydantic-settings (all from `.env`) |

---

## Key Design Principle

> Every threshold, model name, prompt template, and file path is an environment variable. The code has zero hardcoded business logic. Deploying this to a different company's project plans requires only changing `.env`.

---

*See `README.md` for full setup instructions and `READ_FIRST_Deliverables/` for the RAG Methodology document.*
