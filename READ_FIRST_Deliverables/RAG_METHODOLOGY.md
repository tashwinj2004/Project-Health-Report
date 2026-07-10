# RAG Methodology — Zycus Project Health Reporting Agent

> All threshold values in this document **exactly match** the defaults in `backend/config.py`.

---

## 1. Overview

The RAG (Red / Amber / Green) scoring system provides a single composite health signal for each project. It is computed across **five independent metric dimensions**, directly mapping to the factors specified in the assignment brief:

| Assignment Factor | Implementation |
|---|---|
| Schedule slippage | Baseline vs actual finish date variance per task |
| Budget burn | Velocity deficit (actual completion vs expected pace) |
| Milestone health | Task completion rate across all milestones |
| Blockers | Non-empty blocker/comment field count |
| Stakeholder sentiment | NLP keyword scoring of comment text |

The **most pessimistic colour wins** — if any dimension is RED, the overall project status is RED.

> **Assumption:** The provided Excel files do not contain a dedicated budget column. Velocity deficit (actual completion % minus expected completion %) is used as a budget-burn proxy — a project spending resources but delivering less than planned is equivalent to budget overrun in delivery terms.

---

## 2. Schedule Slippage Rules

**Formula:**

```
slippage_days = actual_finish_date − baseline_finish_date
```

A positive value means the task finished late. The worst slippage across all completed or in-progress tasks is used as the representative value.

| Slippage Range (days) | RAG Colour |
|-----------------------|-----------|
| ≤ 5                   | 🟢 GREEN  |
| 6 – 14                | 🟡 AMBER  |
| > 14                  | 🔴 RED    |

*Config keys: `rag_green_max_slippage_days = 5`, `rag_amber_max_slippage_days = 14`*

---

## 3. Task Completion Rate Rules

**Formula:**

```
completion_rate = mean(pct_complete for all tasks with a non-null value)
```

Values are normalised to the range 0.0 – 1.0.

| Completion Rate | RAG Colour |
|-----------------|-----------|
| ≥ 90 %          | 🟢 GREEN  |
| 70 % – 89 %     | 🟡 AMBER  |
| < 70 %          | 🔴 RED    |

*Config keys: `rag_green_min_completion = 0.90`, `rag_amber_min_completion = 0.70`*

---

## 4. Blocker / Risk Rules

| Active Blocker Count | RAG Colour |
|----------------------|-----------|
| 0                    | 🟢 GREEN  |
| 1 – 2                | 🟡 AMBER  |
| ≥ 3                  | 🔴 RED    |

*Blockers are identified from non-empty `blocker_comment` fields in task rows.*

---

## 4a. Velocity Deficit (Budget Burn Proxy)

When no explicit budget column exists, velocity deficit is used as the budget-burn signal:

```
velocity_deficit = actual_completion_rate - expected_completion_rate
expected_rate    = elapsed_project_days / total_project_days
```

| Velocity Deficit | Interpretation |
|---|---|
| ≥ 0% | On or ahead of plan — resources delivering as expected |
| -5% to 0% | Slight underperformance — monitor |
| < -5% | Behind plan — resources not converting to delivery |

A large negative velocity deficit indicates the project is consuming time/resources without proportional task completion — functionally equivalent to budget overrun.

---

## 4b. Stakeholder Sentiment

Derived from NLP analysis of blocker/comment text in the Excel:

```
score = 0.5 + (positive_hits - negative_hits) / (2 × total_comments)
```

**Negative keywords:** risk, delay, blocked, issue, behind, failed, escalate, critical, overdue, hold, stuck, problem, breach, miss

**Positive keywords:** on track, completed, delivered, ahead, resolved, green, done, success, achieved

| Score | Label | RAG |
|---|---|---|
| ≥ 0.6 | Green | 🟢 |
| 0.4 – 0.59 | Amber | 🟡 |
| < 0.4 | Red | 🔴 |

*Sentiment informs the LLM narrative but does not directly alter the composite RAG colour — it is a qualitative enrichment signal.*

---

## 5. Composite Scoring Rule — Most Pessimistic Wins

```
composite_rag = max(slippage_color, completion_color, blocker_color)
               where  GREEN=0 < AMBER=1 < RED=2
```

A project is GREEN only when **all three** dimensions are independently GREEN.

---

## 6. `#UNPARSEABLE` Fallback Assumptions

The following five-step decision tree is applied whenever a cell value cannot be parsed:

```mermaid
flowchart TD
    A[Cell value encountered] --> B{Parse succeeds?}
    B -- Yes --> C[Use parsed value\ndata_quality = clean]
    B -- No --> D{Delta columns\navailable?}
    D -- Yes --> E[Compute from delta\ndata_quality = imputed]
    D -- No --> F{Parent row\nhas value?}
    F -- Yes --> G[Inherit parent value\ndata_quality = imputed]
    F -- No --> H{Sibling task\naverage available?}
    H -- Yes --> I[Use sibling avg\ndata_quality = imputed]
    H -- No --> J[Set to None\ndata_quality = fallback\nlog entry written]
```

Each fallback event is recorded in `ProjectData.imputation_log` so the confidence score can be adjusted proportionally.

---

## 7. Timeline Trajectory

**Formula:**

```
first_half_avg = mean(pct_complete) for first ⌊n/2⌋ tasks
second_half_avg = mean(pct_complete) for remaining tasks
delta = second_half_avg − first_half_avg

IMPROVING     if delta > +0.05
DETERIORATING if delta < −0.05
STABLE        otherwise
```

Trajectory is surfaced as an informational field and feeds the Groq narrative prompt but does not directly alter the RAG colour.

---

## 8. Confidence Score

```
fallback_ratio = count(data_quality == "fallback") / total_tasks
confidence = max(0.30, 1.0 − fallback_ratio × 0.50)
```

A report with 100 % clean data has confidence 1.0; a report with 100 % fallback data has confidence 0.50. The floor is 0.30 to reflect that even a heavily imputed report provides some signal.

---

## 9. Worked Examples

### Example A — Plan B → RED

| Metric          | Value              | Colour |
|-----------------|--------------------|--------|
| Slippage        | 18 days            | 🔴 RED |
| Completion Rate | 45 %               | 🔴 RED |
| Blockers        | 2 (vendor, resource) | 🟡 AMBER |
| **Composite**   | **Most pessimistic** | 🔴 **RED** |

### Example B — S2P → GREEN

| Metric          | Value   | Colour |
|-----------------|---------|--------|
| Slippage        | 2 days  | 🟢 GREEN |
| Completion Rate | 92 %    | 🟢 GREEN |
| Blockers        | 0       | 🟢 GREEN |
| **Composite**   | **All GREEN** | 🟢 **GREEN** |

---

## 10. Threshold Configuration

All thresholds are defined as fields in `backend/config.py` (class `Settings`) and can be overridden via environment variables without touching code:

```python
rag_green_max_slippage_days: int = 5
rag_amber_max_slippage_days: int = 14
rag_green_min_completion: float = 0.90
rag_amber_min_completion: float = 0.70
```
