"""
Tests for ReportScheduler.
Manually triggers one tick; asserts log entry created in MongoDB.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.utils.scheduler import ReportScheduler


@pytest.fixture
def mock_db():
    db = MagicMock()
    col = MagicMock()

    # projects cursor returns one project
    cursor_mock = MagicMock()
    cursor_mock.to_list = AsyncMock(return_value=[
        {"project_id": "sched_proj", "file_path": "data/test.xlsx", "is_active": True}
    ])
    col.find = MagicMock(return_value=cursor_mock)
    col.insert_one = AsyncMock(return_value=MagicMock(inserted_id="log_id"))

    db.__getitem__ = MagicMock(return_value=col)
    return db, col


class TestReportScheduler:
    def test_scheduler_instantiates(self):
        sched = ReportScheduler()
        assert sched._scheduler is not None

    def test_status_dict_keys(self):
        sched = ReportScheduler()
        s = sched.status
        assert "running" in s
        assert "next_run" in s
        assert "last_run_results" in s

    def test_tick_creates_log_entry(self, mock_db):
        db, col = mock_db

        with patch("backend.utils.scheduler.get_database", return_value=db):
            with patch("backend.agents.supervisor.SupervisorAgent") as mock_sup_cls:
                mock_agent = MagicMock()
                mock_agent.run = AsyncMock(
                    return_value=MagicMock(rag_color="GREEN", report_id="r1")
                )
                mock_sup_cls.return_value = mock_agent

                sched = ReportScheduler()
                asyncio.get_event_loop().run_until_complete(sched._tick())

        col.insert_one.assert_called()

    def test_tick_logs_completed_result(self, mock_db):
        db, col = mock_db

        with patch("backend.utils.scheduler.get_database", return_value=db):
            with patch("backend.agents.supervisor.SupervisorAgent") as mock_sup_cls:
                mock_agent = MagicMock()
                mock_agent.run = AsyncMock(
                    return_value=MagicMock(rag_color="AMBER", report_id="r2")
                )
                mock_sup_cls.return_value = mock_agent

                sched = ReportScheduler()
                asyncio.get_event_loop().run_until_complete(sched._tick())

        assert len(sched._last_run_results) == 1
        assert sched._last_run_results[0]["status"] == "completed"

    def test_tick_handles_agent_failure(self, mock_db):
        db, col = mock_db

        with patch("backend.utils.scheduler.get_database", return_value=db):
            with patch("backend.agents.supervisor.SupervisorAgent") as mock_sup_cls:
                mock_agent = MagicMock()
                mock_agent.run = AsyncMock(side_effect=Exception("Pipeline failed"))
                mock_sup_cls.return_value = mock_agent

                sched = ReportScheduler()
                asyncio.get_event_loop().run_until_complete(sched._tick())

        assert sched._last_run_results[0]["status"] == "failed"
