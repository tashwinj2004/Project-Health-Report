"""
Tests for backend/agents/analytics.py

Three ProjectData fixtures: Green, Amber, Red.
Also tests each tool function independently.
"""

import asyncio
from datetime import date, timedelta

import pytest

from backend.agents.analytics import (
    RAGScoringAgent,
    calculate_schedule_variance_raw,
    calculate_task_completion_rate_raw,
    calculate_timeline_trajectory_raw,
    detect_active_blockers_raw,
)
from backend.models import ProjectData, TaskRow


# ------------------------------------------------------------------ #
# Fixtures
# ------------------------------------------------------------------ #

TODAY = date.today()


def _make_tasks(pcts, slippage_days=0, blockers=None):
    tasks = []
    for i, pct in enumerate(pcts):
        is_last = (i == len(pcts) - 1)
        if is_last:
            bf = TODAY - timedelta(days=30)
            af = TODAY - timedelta(days=30 - slippage_days)
        else:
            bf = TODAY + timedelta(days=30)
            af = None
        tasks.append(TaskRow(
            task_name=f"Task {i}",
            baseline_finish=bf,
            actual_finish=af,
            pct_complete=pct,
            blocker_comment=blockers[i] if blockers and i < len(blockers) else None,
            data_quality="clean",
        ))
    return tasks


@pytest.fixture
def green_data():
    return ProjectData(
        project_id="green_proj",
        project_name="Green Project",
        source_file="green.xlsx",
        tasks=_make_tasks([0.95, 0.92, 0.91, 0.93], slippage_days=2),
    )


@pytest.fixture
def amber_data():
    return ProjectData(
        project_id="amber_proj",
        project_name="Amber Project",
        source_file="amber.xlsx",
        tasks=_make_tasks([0.75, 0.72, 0.74], slippage_days=10, blockers=["Minor delay"]),
    )


@pytest.fixture
def red_data():
    return ProjectData(
        project_id="red_proj",
        project_name="Red Project",
        source_file="red.xlsx",
        tasks=_make_tasks(
            [0.40, 0.35, 0.30],
            slippage_days=20,
            blockers=["Vendor blocked", "Resource gap", "Infra failure"],
        ),
    )


@pytest.fixture
def agent():
    return RAGScoringAgent()


# ------------------------------------------------------------------ #
# Tool function tests (independent)
# ------------------------------------------------------------------ #

class TestToolFunctions:
    def test_schedule_variance_positive(self):
        result = calculate_schedule_variance_raw(
            date(2024, 1, 15), date(2024, 1, 20)
        )
        assert isinstance(result, int)
        assert result == 5

    def test_schedule_variance_negative(self):
        result = calculate_schedule_variance_raw(
            date(2024, 1, 20), date(2024, 1, 15)
        )
        assert result == -5

    def test_schedule_variance_none_inputs(self):
        assert calculate_schedule_variance_raw(None, None) == 0

    def test_completion_rate_normal(self):
        tasks = [TaskRow(task_name="T", pct_complete=p) for p in [0.8, 0.9, 1.0]]
        rate = calculate_task_completion_rate_raw(tasks)
        assert rate == pytest.approx(0.9, rel=1e-3)

    def test_completion_rate_with_nones(self):
        tasks = [TaskRow(task_name="T", pct_complete=p) for p in [0.5, None, 0.7]]
        rate = calculate_task_completion_rate_raw(tasks)
        assert rate == pytest.approx(0.6, rel=1e-3)

    def test_detect_blockers_returns_list(self):
        tasks = [
            TaskRow(task_name="T1", blocker_comment="Blocker A"),
            TaskRow(task_name="T2", blocker_comment=None),
            TaskRow(task_name="T3", blocker_comment="Blocker B"),
        ]
        result = detect_active_blockers_raw(tasks)
        assert isinstance(result, list)
        assert len(result) == 2

    def test_timeline_trajectory_improving(self):
        tasks = [TaskRow(task_name=f"T{i}", pct_complete=p)
                 for i, p in enumerate([0.3, 0.4, 0.7, 0.9])]
        assert calculate_timeline_trajectory_raw(tasks) == "IMPROVING"

    def test_timeline_trajectory_deteriorating(self):
        tasks = [TaskRow(task_name=f"T{i}", pct_complete=p)
                 for i, p in enumerate([0.9, 0.8, 0.4, 0.3])]
        assert calculate_timeline_trajectory_raw(tasks) == "DETERIORATING"

    def test_timeline_trajectory_stable(self):
        tasks = [TaskRow(task_name=f"T{i}", pct_complete=0.7) for i in range(4)]
        assert calculate_timeline_trajectory_raw(tasks) == "STABLE"


# ------------------------------------------------------------------ #
# RAGScoringAgent tests
# ------------------------------------------------------------------ #

class TestRAGScoringAgent:
    def test_green_project(self, agent, green_data):
        result = asyncio.get_event_loop().run_until_complete(agent.run(green_data))
        assert result.rag_color == "GREEN"

    def test_amber_project(self, agent, amber_data):
        result = asyncio.get_event_loop().run_until_complete(agent.run(amber_data))
        assert result.rag_color in ("AMBER", "RED")  # amber or worse

    def test_red_project(self, agent, red_data):
        result = asyncio.get_event_loop().run_until_complete(agent.run(red_data))
        assert result.rag_color == "RED"

    def test_result_has_valid_color(self, agent, green_data):
        result = asyncio.get_event_loop().run_until_complete(agent.run(green_data))
        assert result.rag_color in ("GREEN", "AMBER", "RED")

    def test_result_confidence_range(self, agent, green_data):
        result = asyncio.get_event_loop().run_until_complete(agent.run(green_data))
        assert 0.0 <= result.confidence <= 1.0

    def test_result_has_metric_breakdown(self, agent, red_data):
        result = asyncio.get_event_loop().run_until_complete(agent.run(red_data))
        assert "slippage_color" in result.metric_breakdown
        assert "completion_color" in result.metric_breakdown

    def test_result_has_threshold_applied(self, agent, green_data):
        result = asyncio.get_event_loop().run_until_complete(agent.run(green_data))
        assert "green_max_slippage_days" in result.threshold_applied

    def test_completion_rate_in_result(self, agent, green_data):
        result = asyncio.get_event_loop().run_until_complete(agent.run(green_data))
        assert result.completion_rate > 0.0

    def test_empty_tasks_returns_result(self, agent):
        data = ProjectData(project_id="empty", project_name="Empty", source_file="x.xlsx")
        result = asyncio.get_event_loop().run_until_complete(agent.run(data))
        assert result is not None
        assert result.rag_color in ("GREEN", "AMBER", "RED")
