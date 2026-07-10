"""
Tests for SupervisorAgent — mocks ChatGroq so no real API call is made.
"""

import asyncio
import os
import tempfile
from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import openpyxl
import pytest

from backend.agents.supervisor import SupervisorAgent
from backend.models import HealthReport, ProjectData, TaskRow


# ------------------------------------------------------------------ #
# Helpers
# ------------------------------------------------------------------ #

def _make_xlsx(path: str) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Project Plan"
    ws.append(["Task Name", "Baseline Start", "Baseline Finish",
                "Actual Start", "Actual Finish", "% Complete", "Comments"])
    today = date.today()
    ws.append(["Task A", str(today - timedelta(30)), str(today - timedelta(10)),
                str(today - timedelta(30)), str(today - timedelta(10)), 0.9, "Done"])
    ws.append(["Task B", str(today - timedelta(10)), str(today),
                str(today - timedelta(10)), None, 0.6, "In progress"])
    wb.save(path)


@pytest.fixture(scope="module")
def test_xlsx(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("sup")
    p = str(tmp / "test.xlsx")
    _make_xlsx(p)
    return p


@pytest.fixture(scope="module")
def mock_db():
    """Fake AsyncIOMotorDatabase with a mock collection."""
    db = MagicMock()
    col = MagicMock()
    col.insert_one = AsyncMock(return_value=MagicMock(inserted_id="fake_id"))
    db.__getitem__ = MagicMock(return_value=col)
    return db


class TestSupervisorAgent:
    def test_returns_health_report(self, test_xlsx, mock_db):
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(
            return_value=MagicMock(content="The project is on track with minor risks.")
        )

        agent = SupervisorAgent(db=mock_db)
        agent._reasoner._llm = mock_llm  # inject directly
        report = asyncio.get_event_loop().run_until_complete(
            agent.run(project_id="test_proj", file_path=test_xlsx)
        )
        assert isinstance(report, HealthReport)

    def test_report_has_nonempty_narrative(self, test_xlsx, mock_db):
        agent = SupervisorAgent(db=mock_db)
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(
            return_value=MagicMock(content="Narrative text goes here for VP review.")
        )
        agent._reasoner._llm = mock_llm

        report = asyncio.get_event_loop().run_until_complete(
            agent.run(project_id="test_proj2", file_path=test_xlsx)
        )
        assert report.narrative
        assert len(report.narrative) > 10

    def test_report_has_valid_rag_color(self, test_xlsx, mock_db):
        agent = SupervisorAgent(db=mock_db)
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content="All good."))
        agent._reasoner._llm = mock_llm

        report = asyncio.get_event_loop().run_until_complete(
            agent.run(project_id="test_proj3", file_path=test_xlsx)
        )
        assert report.rag_color in ("GREEN", "AMBER", "RED")

    def test_db_insert_called(self, test_xlsx, mock_db):
        agent = SupervisorAgent(db=mock_db)
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content="Summary."))
        agent._reasoner._llm = mock_llm

        col_mock = MagicMock()
        col_mock.insert_one = AsyncMock(return_value=MagicMock(inserted_id="x"))
        mock_db.__getitem__ = MagicMock(return_value=col_mock)

        asyncio.get_event_loop().run_until_complete(
            agent.run(project_id="test_proj4", file_path=test_xlsx)
        )
        col_mock.insert_one.assert_called_once()

    def test_fallback_narrative_on_llm_error(self, test_xlsx, mock_db):
        """When LLM fails, fallback narrative is used — no exception propagates."""
        agent = SupervisorAgent(db=mock_db)
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(side_effect=Exception("API down"))
        agent._reasoner._llm = mock_llm

        report = asyncio.get_event_loop().run_until_complete(
            agent.run(project_id="test_proj5", file_path=test_xlsx)
        )
        assert report is not None
        assert report.narrative
