"""
Tests for backend/agents/parsers.py
Creates a synthetic workbook with clean, #UNPARSEABLE, and missing-pct rows.
"""

import asyncio
import os
import tempfile

import openpyxl
import pytest

from backend.agents.parsers import DataExtractionAgent


def _make_test_workbook(path: str) -> None:
    """Create a minimal Project Plan workbook for testing."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Project Plan"

    # Header row
    ws.append([
        "Task Name", "Baseline Start", "Baseline Finish",
        "Actual Start", "Actual Finish", "% Complete", "Comments",
    ])

    # Row 1 — clean row
    ws.append([
        "Design Phase",
        "2024-01-01", "2024-01-15",
        "2024-01-01", "2024-01-15",
        0.85, "On track",
    ])

    # Row 2 — #UNPARSEABLE dates
    ws.append([
        "Build Phase",
        "#UNPARSEABLE", "#UNPARSEABLE",
        "#UNPARSEABLE", "#UNPARSEABLE",
        0.60, "Date data corrupt",
    ])

    # Row 3 — missing % complete (None)
    ws.append([
        "Test Phase",
        "2024-02-01", "2024-02-28",
        "2024-02-01", None,
        None, "UAT pending",
    ])

    wb.save(path)


@pytest.fixture(scope="module")
def test_workbook_path(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("data")
    path = str(tmp / "test_project.xlsx")
    _make_test_workbook(path)
    return path


@pytest.fixture(scope="module")
def agent():
    return DataExtractionAgent()


class TestDataExtractionAgent:
    def test_no_exception_on_clean_workbook(self, agent, test_workbook_path):
        result = asyncio.get_event_loop().run_until_complete(
            agent.run(test_workbook_path, project_id="test_proj")
        )
        assert result is not None

    def test_returns_project_data(self, agent, test_workbook_path):
        from backend.models import ProjectData
        result = asyncio.get_event_loop().run_until_complete(
            agent.run(test_workbook_path, project_id="test_proj")
        )
        assert isinstance(result, ProjectData)

    def test_extracts_three_tasks(self, agent, test_workbook_path):
        result = asyncio.get_event_loop().run_until_complete(
            agent.run(test_workbook_path, project_id="test_proj")
        )
        assert len(result.tasks) == 3

    def test_clean_row_quality(self, agent, test_workbook_path):
        result = asyncio.get_event_loop().run_until_complete(
            agent.run(test_workbook_path, project_id="test_proj")
        )
        clean = result.tasks[0]
        assert clean.task_name == "Design Phase"
        assert clean.data_quality == "clean"
        assert clean.pct_complete == pytest.approx(0.85)

    def test_unparseable_row_flagged(self, agent, test_workbook_path):
        result = asyncio.get_event_loop().run_until_complete(
            agent.run(test_workbook_path, project_id="test_proj")
        )
        bad = result.tasks[1]
        assert bad.data_quality == "fallback"
        assert bad.baseline_start is None
        assert bad.baseline_finish is None

    def test_missing_pct_imputed(self, agent, test_workbook_path):
        result = asyncio.get_event_loop().run_until_complete(
            agent.run(test_workbook_path, project_id="test_proj")
        )
        imputed = result.tasks[2]
        # pct was None — should be imputed from sibling avg
        assert imputed.pct_complete is not None
        assert imputed.data_quality in ("imputed", "fallback")

    def test_imputation_log_populated(self, agent, test_workbook_path):
        result = asyncio.get_event_loop().run_until_complete(
            agent.run(test_workbook_path, project_id="test_proj")
        )
        assert len(result.imputation_log) > 0
        # Should mention the unparseable row
        combined = " ".join(result.imputation_log)
        assert "unparseable" in combined.lower() or "fallback" in combined.lower()

    def test_missing_file_does_not_raise(self, agent):
        result = asyncio.get_event_loop().run_until_complete(
            agent.run("/nonexistent/path/project.xlsx", project_id="bad")
        )
        assert result is not None
        assert len(result.imputation_log) > 0
