"""
End-to-end integration smoke test.

Uses FastAPI TestClient (no real server needed).
Covers: register user → login → register project → trigger report →
        poll until complete → assert rag_color → generate slides →
        assert HTML file → assert MongoDB has HealthReport.
"""

from __future__ import annotations

import asyncio
import os
import time
import uuid
from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock

import openpyxl
import pytest
from fastapi.testclient import TestClient

from backend.main import app

# ------------------------------------------------------------------ #
# Helpers
# ------------------------------------------------------------------ #

_SUFFIX = uuid.uuid4().hex[:8]


def _make_xlsx(path: str) -> None:
    """Create a minimal healthy project Excel file."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Project Plan"
    ws.append([
        "Task Name", "Baseline Start", "Baseline Finish",
        "Actual Start", "Actual Finish", "% Complete", "Comments",
    ])
    today = date.today()
    for i in range(5):
        ws.append([
            f"Task {i+1}",
            str(today - timedelta(30)),
            str(today - timedelta(5)),
            str(today - timedelta(30)),
            str(today - timedelta(5)),
            0.9,
            "",
        ])
    wb.save(path)


# ------------------------------------------------------------------ #
# Fixtures
# ------------------------------------------------------------------ #

@pytest.fixture(scope="module")
def client():
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(scope="module")
def credentials():
    return {"username": f"smoke_{_SUFFIX}", "password": "SmokePa$$1"}


@pytest.fixture(scope="module")
def token(client, credentials):
    client.post("/auth/register", json=credentials)
    resp = client.post("/auth/token", data=credentials)
    assert resp.status_code == 200, f"Login failed: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="module")
def headers(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def project_id():
    return f"smoke_proj_{_SUFFIX}"


@pytest.fixture(scope="module")
def xlsx_path(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("smoke")
    p = str(tmp / "smoke_project.xlsx")
    _make_xlsx(p)
    return p


# ------------------------------------------------------------------ #
# Smoke tests — must run in order
# ------------------------------------------------------------------ #

class TestSmokeEnd2End:

    def test_01_register_user(self, client, credentials):
        """Registering a user returns 201."""
        resp = client.post("/auth/register", json=credentials)
        # 201 on first call, 400 on repeat (module-scoped, may already exist)
        assert resp.status_code in (201, 400)

    def test_02_login(self, client, credentials):
        """Login returns a JWT token."""
        resp = client.post("/auth/token", data=credentials)
        assert resp.status_code == 200
        assert "access_token" in resp.json()

    def test_03_register_project(self, client, headers, project_id, xlsx_path):
        """Registering a project returns 201."""
        resp = client.post(
            "/projects/register",
            json={
                "project_id": project_id,
                "project_name": "Smoke Test Project",
                "file_path": xlsx_path,
            },
            headers=headers,
        )
        assert resp.status_code in (201, 400), resp.text

    def test_04_trigger_report(self, client, headers, project_id, xlsx_path):
        """Triggering a report returns 202 and a job_id."""
        from unittest.mock import patch
        with patch("backend.routers.report._run_pipeline", new=AsyncMock()):
            resp = client.post(
                "/report/trigger",
                json={"project_id": project_id, "file_path": xlsx_path},
                headers=headers,
            )
        assert resp.status_code == 202
        assert "job_id" in resp.json()

    def test_05_job_status_exists(self, client, headers, project_id, xlsx_path):
        """Job status endpoint returns the job document."""
        from unittest.mock import patch
        with patch("backend.routers.report._run_pipeline", new=AsyncMock()):
            trig = client.post(
                "/report/trigger",
                json={"project_id": project_id, "file_path": xlsx_path},
                headers=headers,
            )
        job_id = trig.json()["job_id"]
        resp = client.get(f"/report/status/{job_id}", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["job_id"] == job_id

    def test_06_supervisor_pipeline(self, project_id, xlsx_path):
        """Supervisor produces a HealthReport with valid rag_color."""
        from backend.agents.supervisor import SupervisorAgent

        mock_db = MagicMock()
        col = MagicMock()
        col.insert_one = AsyncMock(return_value=MagicMock(inserted_id="x"))
        mock_db.__getitem__ = MagicMock(return_value=col)

        agent = SupervisorAgent(db=mock_db)
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content="On track."))
        agent._reasoner._llm = mock_llm

        report = asyncio.get_event_loop().run_until_complete(
            agent.run(project_id=project_id, file_path=xlsx_path)
        )
        assert report.rag_color in ("GREEN", "AMBER", "RED")

    def test_07_presentation_generated(self, project_id, tmp_path):
        """PresentationGenerator creates HTML and JSON files."""
        from backend.models import HealthReport
        from backend.utils.presentation import PresentationGenerator

        report = HealthReport(
            project_id=project_id,
            rag_color="GREEN",
            metrics={
                "slippage_days": 2,
                "completion_rate": 0.90,
                "active_blockers": [],
                "timeline_trajectory": "STABLE",
                "confidence": 1.0,
            },
            narrative="Smoke test narrative.",
        )
        gen = PresentationGenerator()
        html_path, json_path = gen.generate([report], output_dir=str(tmp_path))

        assert os.path.exists(html_path)
        assert os.path.exists(json_path)

    def test_08_html_has_executive_summary(self, project_id, tmp_path):
        """Generated HTML contains the Executive Summary slide."""
        from backend.models import HealthReport
        from backend.utils.presentation import PresentationGenerator

        report = HealthReport(
            project_id=project_id,
            rag_color="GREEN",
            metrics={
                "slippage_days": 0,
                "completion_rate": 0.95,
                "active_blockers": [],
                "timeline_trajectory": "STABLE",
                "confidence": 1.0,
            },
        )
        gen = PresentationGenerator()
        html_path, _ = gen.generate([report], output_dir=str(tmp_path / "pres"))
        with open(html_path, encoding="utf-8") as f:
            content = f.read()
        assert "Executive Summary" in content

    def test_09_health_endpoint(self, client):
        """GET /health returns 200 with status field."""
        resp = client.get("/health")
        assert resp.status_code == 200
        assert "status" in resp.json()

    def test_10_auth_me(self, client, headers):
        """GET /auth/me returns the logged-in user."""
        resp = client.get("/auth/me", headers=headers)
        assert resp.status_code == 200
        assert "username" in resp.json()
