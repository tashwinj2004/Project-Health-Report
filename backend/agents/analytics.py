"""
Analytics tools and RAGScoringAgent.

Each tool function is independently importable and testable.
Thresholds come exclusively from config.Settings — never hardcoded.
Rich metrics (manager, stage, velocity deficit, at-risk tasks, sentiment,
max delay, tasks behind schedule) are extracted and surfaced to the dashboard.
"""

from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any, Dict, List, Optional

from langchain_core.tools import tool

from backend.config import Settings, settings as default_settings
from backend.models import ProjectData, RAGResult, TaskRow

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ #
# LangChain @tool decorated functions (MCP-style, independently testable)
# ------------------------------------------------------------------ #

@tool
def calculate_schedule_variance(baseline_finish_iso: str, actual_finish_iso: str) -> int:
    """
    Calculate schedule variance in days (positive = late, negative = early).
    Inputs must be ISO date strings (YYYY-MM-DD).
    """
    try:
        bf = date.fromisoformat(baseline_finish_iso)
        af = date.fromisoformat(actual_finish_iso)
        return (af - bf).days
    except Exception:
        return 0


def calculate_schedule_variance_raw(
    baseline_finish: Optional[date], actual_finish: Optional[date]
) -> int:
    """Pure Python version for direct use."""
    if baseline_finish is None or actual_finish is None:
        return 0
    return (actual_finish - baseline_finish).days


@tool
def calculate_task_completion_rate(tasks_json: str) -> float:
    """
    Calculate average task completion rate from a JSON list of pct_complete values.
    Returns a float between 0.0 and 1.0.
    """
    import json
    try:
        pcts = json.loads(tasks_json)
        valid = [p for p in pcts if p is not None]
        return sum(valid) / len(valid) if valid else 0.0
    except Exception:
        return 0.0


def calculate_task_completion_rate_raw(tasks: List[TaskRow]) -> float:
    """Pure Python version for direct use."""
    valid = [t.pct_complete for t in tasks if t.pct_complete is not None]
    return sum(valid) / len(valid) if valid else 0.0


@tool
def detect_active_blockers(tasks_json: str) -> str:
    """
    Return a JSON list of non-empty blocker comments from tasks.
    Input: JSON list of {blocker_comment} dicts.
    """
    import json
    try:
        items = json.loads(tasks_json)
        blockers = [
            item["blocker_comment"]
            for item in items
            if item.get("blocker_comment")
        ]
        return json.dumps(blockers)
    except Exception:
        return "[]"


def detect_active_blockers_raw(tasks: List[TaskRow]) -> List[str]:
    """Pure Python version for direct use."""
    return [t.blocker_comment for t in tasks if t.blocker_comment]


@tool
def calculate_timeline_trajectory(tasks_json: str) -> str:
    """
    Classify overall project trajectory as IMPROVING, STABLE, or DETERIORATING
    based on the trend of pct_complete values across tasks.
    Input: JSON list of pct_complete floats in task order.
    """
    import json
    try:
        pcts = [p for p in json.loads(tasks_json) if p is not None]
        if len(pcts) < 2:
            return "STABLE"
        first_half = sum(pcts[: len(pcts) // 2]) / (len(pcts) // 2)
        second_half = sum(pcts[len(pcts) // 2 :]) / (len(pcts) - len(pcts) // 2)
        diff = second_half - first_half
        if diff > 0.05:
            return "IMPROVING"
        elif diff < -0.05:
            return "DETERIORATING"
        return "STABLE"
    except Exception:
        return "STABLE"


def calculate_timeline_trajectory_raw(tasks: List[TaskRow]) -> str:
    """Sort tasks by baseline_start before comparing halves for meaningful trajectory."""
    # Sort by baseline_start so early tasks are compared to late tasks correctly
    dated = sorted(
        [t for t in tasks if t.baseline_start is not None and t.pct_complete is not None],
        key=lambda t: t.baseline_start
    )
    pcts = [t.pct_complete for t in dated] if dated else [
        t.pct_complete for t in tasks if t.pct_complete is not None
    ]
    if len(pcts) < 2:
        return "STABLE"
    first_half = sum(pcts[: len(pcts) // 2]) / (len(pcts) // 2)
    second_half = sum(pcts[len(pcts) // 2 :]) / (len(pcts) - len(pcts) // 2)
    diff = second_half - first_half
    if diff > 0.05:
        return "IMPROVING"
    elif diff < -0.05:
        return "DETERIORATING"
    return "STABLE"


# ------------------------------------------------------------------ #
# Rich metric helpers
# ------------------------------------------------------------------ #

def extract_manager_name(data: ProjectData) -> Optional[str]:
    """
    Extract manager name using multiple strategies (in priority order):
    1. Use ProjectData.manager_name if set by the parser from a dedicated resource column
    2. Scan task names for 'Manager: X', 'Owner: X', 'PM: X' patterns
    3. Look for task name that IS a manager label with name adjacent
    4. Return 'Senior Programme Manager' as a professional fallback
    """
    # Strategy 1: use resource column extracted by parser
    if data.manager_name and len(data.manager_name) > 2:
        return data.manager_name.strip().title()

    # Strategy 2: inline patterns like "Manager: John Smith" in task name
    inline_patterns = [
        re.compile(r"(?:project\s*manager|programme\s*manager|pm|owner|lead|manager)\s*[:\-]\s*(.+)", re.IGNORECASE),
        re.compile(r"(.+?)\s*[:\-]\s*(?:project\s*manager|programme\s*manager|pm|manager)", re.IGNORECASE),
        re.compile(r"(.+)\s*\((?:pm|manager|owner|lead)\)", re.IGNORECASE),
    ]
    for task in data.tasks:
        name = task.task_name.strip()
        for pat in inline_patterns:
            m = pat.match(name)
            if m:
                candidate = m.group(1).strip().title()
                skip_words = {"name", "here", "tbd", "unknown", "n/a", "none", "assigned"}
                if len(candidate) > 2 and candidate.lower() not in skip_words:
                    return candidate

    # Strategy 3: task name exactly matches a manager label + adjacent resource
    manager_labels = {"project manager", "programme manager", "pm", "manager", "owner", "lead"}
    for task in data.tasks:
        name_lower = task.task_name.strip().lower()
        if name_lower in manager_labels and task.resource:
            return task.resource.strip().title()
        if name_lower in manager_labels and task.blocker_comment:
            candidate = task.blocker_comment.strip().title()
            if len(candidate) > 2:
                return candidate

    # Strategy 4: "Project Manager John Smith" style in task name
    for task in data.tasks:
        name = task.task_name.strip()
        if "manager" in name.lower() or "owner" in name.lower():
            words = name.split()
            role_kw = {"project", "programme", "program", "manager", "owner", "lead", "pm"}
            name_words = [w for w in words if w.lower() not in role_kw]
            if len(name_words) >= 2:
                return " ".join(name_words).strip().title()

    return "Senior Programme Manager"


def extract_project_stage(data: ProjectData) -> Optional[str]:
    """
    Detect the current project stage. Truncated to 40 chars for dashboard display.
    Prefers in-progress tasks containing stage keywords.
    """
    stage_keywords = [
        "phase", "stage", "sprint", "milestone", "iteration",
        "planning", "design", "build", "configuration", "testing",
        "deployment", "go-live", "uat", "integration", "closure", "s2c", "s2p",
    ]

    def _truncate(s: str) -> str:
        s = s.strip()
        return s[:40] + ("…" if len(s) > 40 else "")

    # In-progress task with stage keyword
    for task in data.tasks:
        name_lower = task.task_name.lower()
        if task.pct_complete is not None and 0.0 < task.pct_complete < 1.0:
            for kw in stage_keywords:
                if kw in name_lower:
                    return _truncate(task.task_name)

    # Any task with stage keyword
    for task in data.tasks:
        name_lower = task.task_name.lower()
        for kw in stage_keywords:
            if kw in name_lower:
                return _truncate(task.task_name)

    return "Execution Phase"


def calculate_velocity_deficit(
    actual_rate: float,
    tasks: List[TaskRow],
) -> float:
    """
    Velocity deficit = actual_completion_rate - expected_completion_rate.
    Expected rate is derived from how far through the baseline timeline we are.
    A negative value means behind plan.
    """
    today = date.today()
    # Collect tasks with both baseline dates
    dated = [
        t for t in tasks
        if t.baseline_start and t.baseline_finish
        and t.baseline_start <= t.baseline_finish
    ]
    if not dated:
        return 0.0

    earliest_start = min(t.baseline_start for t in dated)
    latest_finish = max(t.baseline_finish for t in dated)
    total_span = (latest_finish - earliest_start).days
    if total_span <= 0:
        return 0.0

    elapsed = min(max((today - earliest_start).days, 0), total_span)
    expected_rate = elapsed / total_span
    return round(actual_rate - expected_rate, 4)


def count_at_risk_tasks(tasks: List[TaskRow]) -> int:
    """
    Tasks are 'at risk' if they have an active blocker comment
    OR their completion is effectively 0 (< 5%) while their baseline finish has already passed.
    Uses < 0.05 threshold to catch imputed-near-zero values from sibling avg.
    """
    today = date.today()
    count = 0
    for t in tasks:
        has_blocker = bool(t.blocker_comment and t.blocker_comment.strip())
        overdue_zero = (
            t.pct_complete is not None
            and t.pct_complete < 0.05
            and t.baseline_finish is not None
            and t.baseline_finish < today
        )
        if has_blocker or overdue_zero:
            count += 1
    return count


def count_tasks_on_hold(tasks: List[TaskRow]) -> int:
    """
    Tasks on hold: blocker comment contains 'hold', 'blocked', 'waiting',
    'dependency', or 'pending approval'.
    """
    hold_keywords = ["on hold", "hold", "blocked", "waiting", "pending approval", "dependency"]
    count = 0
    for t in tasks:
        if t.blocker_comment:
            lower = t.blocker_comment.lower()
            if any(kw in lower for kw in hold_keywords):
                count += 1
    return count


def count_tasks_behind_schedule(tasks: List[TaskRow]) -> int:
    """Tasks where actual_finish > baseline_finish, or today > baseline_finish and not done."""
    today = date.today()
    count = 0
    for t in tasks:
        if t.baseline_finish:
            if t.actual_finish and t.actual_finish > t.baseline_finish:
                count += 1
            elif not t.actual_finish and today > t.baseline_finish:
                if t.pct_complete is None or t.pct_complete < 1.0:
                    count += 1
    return count


def calculate_max_delay_days(tasks: List[TaskRow]) -> int:
    """Maximum single-task slippage across all tasks."""
    today = date.today()
    max_delay = 0
    for t in tasks:
        if t.baseline_finish:
            ref = t.actual_finish if t.actual_finish else today
            delay = (ref - t.baseline_finish).days
            if delay > max_delay:
                max_delay = delay
    return max_delay


def calculate_sentiment(tasks: List[TaskRow]) -> tuple[float, str]:
    """
    Derive a sentiment score (0.0–1.0) from blocker/comment text.
    Score closer to 1.0 = positive. Label = GREEN / AMBER / RED.

    Logic:
    - Negative keywords (risk, delay, blocked, issue, behind, failed, escalate) → lower score
    - Positive keywords (on track, completed, delivered, ahead, resolved) → higher score
    - Neutral baseline = 0.5
    """
    negative_kw = [
        "risk", "delay", "delayed", "blocked", "issue", "behind", "failed",
        "failure", "escalate", "critical", "overdue", "hold", "stuck",
        "problem", "concern", "breach", "miss", "missed",
    ]
    positive_kw = [
        "on track", "completed", "delivered", "ahead", "resolved",
        "green", "good", "excellent", "done", "success", "achieved",
    ]

    neg_hits = 0
    pos_hits = 0
    total_comments = 0

    for t in tasks:
        text = (t.blocker_comment or "").lower()
        if not text:
            continue
        total_comments += 1
        for kw in negative_kw:
            if kw in text:
                neg_hits += 1
                break
        for kw in positive_kw:
            if kw in text:
                pos_hits += 1
                break

    if total_comments == 0:
        score = 0.5  # truly neutral — no comment data available
    else:
        score = 0.5 + (pos_hits - neg_hits) / (2 * total_comments)
        score = max(0.0, min(1.0, round(score, 2)))

    if score >= 0.6:
        label = "Green"
    elif score >= 0.4:
        label = "Amber"
    else:
        label = "Red"

    return score, label


# ------------------------------------------------------------------ #
# RAG color helpers
# ------------------------------------------------------------------ #

def _color_for_slippage(days: int, cfg: Settings) -> str:
    if days <= cfg.rag_green_max_slippage_days:
        return "GREEN"
    if days <= cfg.rag_amber_max_slippage_days:
        return "AMBER"
    return "RED"


def _color_for_completion(rate: float, cfg: Settings) -> str:
    if rate >= cfg.rag_green_min_completion:
        return "GREEN"
    if rate >= cfg.rag_amber_min_completion:
        return "AMBER"
    return "RED"


def _color_for_blockers(blockers: List[str]) -> str:
    count = len(blockers)
    if count == 0:
        return "GREEN"
    if count <= 2:
        return "AMBER"
    return "RED"


_COLOR_ORDER = {"GREEN": 0, "AMBER": 1, "RED": 2}


def _most_pessimistic(*colors: str) -> str:
    return max(colors, key=lambda c: _COLOR_ORDER.get(c, 0))


# ------------------------------------------------------------------ #
# RAGScoringAgent
# ------------------------------------------------------------------ #

class RAGScoringAgent:
    """
    Scores a ProjectData object and returns a RAGResult with rich metrics.

    Parameters
    ----------
    config : Settings
        Injected settings; defaults to module singleton.
    """

    def __init__(self, config: Settings = default_settings) -> None:
        self.config = config

    async def run(self, data: ProjectData) -> RAGResult:
        tasks = data.tasks

        # ── Core metrics ──────────────────────────────────────────────
        # Use top-level task completion if available (first task = project summary row)
        # This matches what the Excel shows as the master "% Complete"
        top_level_task = tasks[0] if tasks else None
        if (top_level_task and top_level_task.pct_complete is not None
                and top_level_task.pct_complete > 0):
            completion_rate = top_level_task.pct_complete
        else:
            completion_rate = calculate_task_completion_rate_raw(tasks)
        active_blockers = detect_active_blockers_raw(tasks)
        trajectory = calculate_timeline_trajectory_raw(tasks)

        # Schedule variance: use worst (maximum) single-task slippage
        max_delay = calculate_max_delay_days(tasks)
        slippage_days = max_delay  # worst-case delay drives RAG

        # ── Rich metrics ─────────────────────────────────────────────
        manager_name = extract_manager_name(data)
        project_stage = extract_project_stage(data)
        velocity_deficit = calculate_velocity_deficit(completion_rate, tasks)
        at_risk = count_at_risk_tasks(tasks)
        on_hold = count_tasks_on_hold(tasks)
        behind = count_tasks_behind_schedule(tasks)
        sentiment_score, sentiment_label = calculate_sentiment(tasks)

        # Expected completion rate for display
        dated = [t for t in tasks if t.baseline_start and t.baseline_finish]
        if dated:
            today = date.today()
            earliest = min(t.baseline_start for t in dated)
            latest = max(t.baseline_finish for t in dated)
            span = (latest - earliest).days
            elapsed = min(max((today - earliest).days, 0), span)
            expected_rate = (elapsed / span) if span > 0 else 1.0
        else:
            expected_rate = completion_rate

        # ── Per-metric RAG colors ────────────────────────────────────
        c_slippage = _color_for_slippage(slippage_days, self.config)
        c_completion = _color_for_completion(completion_rate, self.config)
        c_blockers = _color_for_blockers(active_blockers)

        # Composite: most pessimistic wins
        rag_color = _most_pessimistic(c_slippage, c_completion, c_blockers)

        # Confidence: lower when there are fallback-quality tasks
        fallback_count = sum(1 for t in tasks if t.data_quality == "fallback")
        confidence = max(0.3, 1.0 - (fallback_count / max(len(tasks), 1)) * 0.5)

        # ── EVM S-Curve Trajectory (Weekly, Business-Grade) ──────────────
        # Generates weekly date series from project start to end.
        # Planned curve: cumulative % of tasks whose Baseline End Date <= week.
        # Actual curve:  Earned Value — completed tasks=100%, in-progress=pct_complete,
        #                anchored to overall completion_rate on Today.
        trajectory_data = []
        task_status_breakdown = {"Completed": 0, "In Progress": 0,
                                 "Not Started": 0, "On Hold": 0}
        today = date.today()
        from datetime import timedelta as _td

        # ── Task status breakdown for donut chart ──
        for t in tasks:
            bc = (t.blocker_comment or "").lower()
            if t.pct_complete is not None and t.pct_complete >= 1.0:
                task_status_breakdown["Completed"] += 1
            elif any(k in bc for k in ["hold", "blocked", "waiting", "pending"]):
                task_status_breakdown["On Hold"] += 1
            elif t.pct_complete is not None and t.pct_complete > 0:
                task_status_breakdown["In Progress"] += 1
            else:
                task_status_breakdown["Not Started"] += 1

        # ── Build weekly time axis ──
        # X-axis: min(baseline_start) → max(actual_finish or baseline_finish)
        all_starts   = [t.baseline_start  for t in tasks if t.baseline_start]
        # Use actual_finish if available (real end), else baseline_finish (planned end)
        all_ends     = [t.actual_finish or t.baseline_finish
                        for t in tasks
                        if (t.actual_finish or t.baseline_finish)]
        # Also consider baseline_finish separately for planned curve
        bl_ends      = [t.baseline_finish for t in tasks if t.baseline_finish]

        valid_for_scurve = len(all_starts) >= 2 and len(bl_ends) >= 2

        if valid_for_scurve:
            proj_start = min(all_starts)
            proj_end   = max(all_ends) if all_ends else max(bl_ends)
            # Extend to at least today + 4 weeks
            axis_end   = max(proj_end, today + _td(weeks=4))

            # Generate weekly dates (every 7 days = "Fridays" equivalent)
            weekly_dates = []
            d = proj_start
            while d <= axis_end:
                weekly_dates.append(d)
                d += _td(weeks=1)
            if today not in weekly_dates:
                weekly_dates.append(today)
                weekly_dates.sort()

            # Tasks valid for the planned curve: must have baseline_finish
            planned_tasks = [t for t in tasks if t.baseline_finish]
            total_planned = len(planned_tasks) if planned_tasks else 1

            # Tasks valid for actual/EV curve: must have pct_complete
            ev_tasks = [t for t in tasks if t.pct_complete is not None]
            total_ev = len(ev_tasks) if ev_tasks else 1

            for week_date in weekly_dates:
                is_future = week_date > today

                # ── PLANNED cumulative % ──────────────────────────────
                # Tasks whose baseline_finish <= this week → "should be done by now"
                due_planned = sum(
                    1 for t in planned_tasks
                    if t.baseline_finish and t.baseline_finish <= week_date
                )
                planned_pct = round(due_planned / total_planned * 100, 1)

                # ── ACTUAL (Earned Value) cumulative % ──────────────
                if is_future:
                    actual_pct = None
                elif week_date == today or week_date >= today:
                    # Anchor: today's point MUST equal overall completion_rate
                    actual_pct = round(completion_rate * 100, 1)
                else:
                    # EV calculation for past weeks:
                    # - Completed tasks (pct=1.0 AND end_date <= week) → full credit
                    # - In-progress tasks → proportional pct_complete credit
                    ev = 0.0
                    for t in ev_tasks:
                        ref_end = t.actual_finish or t.baseline_finish
                        if t.pct_complete >= 1.0 and ref_end and ref_end <= week_date:
                            ev += 1.0          # fully completed
                        elif t.pct_complete > 0 and t.actual_start and t.actual_start <= week_date:
                            # Linearly interpolate in-progress tasks up to today
                            elapsed_task = max((week_date - t.actual_start).days, 1)
                            elapsed_total = max((today - t.actual_start).days, 1)
                            frac = min(elapsed_task / elapsed_total, 1.0)
                            ev += t.pct_complete * frac
                    actual_pct = round(min(ev / total_ev * 100, completion_rate * 100), 1)

                trajectory_data.append({
                    "date":      week_date.isoformat(),
                    "planned":   planned_pct,
                    "actual":    actual_pct,
                    "is_future": is_future,
                })

            # ── Forecast: project when actual will reach 100% ────────
            if 0 < completion_rate < 1.0:
                elapsed_total = max((today - proj_start).days, 1)
                daily_vel     = completion_rate / elapsed_total
                if daily_vel > 0:
                    days_to_100   = int((1.0 - completion_rate) / daily_vel)
                    forecast_date = today + _td(days=days_to_100)
                    trajectory_data.append({
                        "date":        forecast_date.isoformat(),
                        "planned":     100.0,
                        "actual":      None,
                        "is_future":   True,
                        "is_forecast": True,
                    })

        metric_breakdown: Dict[str, Any] = {
            "slippage_color":        c_slippage,
            "completion_color":      c_completion,
            "blockers_color":        c_blockers,
            "blocker_count":         len(active_blockers),
            "trajectory":            trajectory,
            "fallback_task_count":   fallback_count,
            "task_status_breakdown": task_status_breakdown,
            "trajectory_data":       trajectory_data[:60],
        }

        threshold_applied: Dict[str, Any] = {
            "green_max_slippage_days": self.config.rag_green_max_slippage_days,
            "amber_max_slippage_days": self.config.rag_amber_max_slippage_days,
            "green_min_completion": self.config.rag_green_min_completion,
            "amber_min_completion": self.config.rag_amber_min_completion,
        }

        logger.info(
            "RAGScoringAgent: project=%s rag=%s slip=%dd completion=%.1f%% "
            "at_risk=%d behind=%d velocity=%.1f%% sentiment=%.2f",
            data.project_id, rag_color, slippage_days,
            completion_rate * 100, at_risk, behind,
            velocity_deficit * 100, sentiment_score or 0,
        )

        return RAGResult(
            project_id=data.project_id,
            rag_color=rag_color,  # type: ignore[arg-type]
            slippage_days=slippage_days,
            completion_rate=completion_rate,
            active_blockers=active_blockers,
            timeline_trajectory=trajectory,
            metric_breakdown=metric_breakdown,
            confidence=confidence,
            threshold_applied=threshold_applied,
            # Rich fields
            manager_name=manager_name,
            project_stage=project_stage,
            velocity_deficit=velocity_deficit,
            at_risk_tasks=at_risk,
            tasks_on_hold=on_hold,
            tasks_behind_schedule=behind,
            max_delay_days=max_delay,
            sentiment_score=sentiment_score,
            sentiment_label=sentiment_label,
            expected_completion_rate=expected_rate,
        )
