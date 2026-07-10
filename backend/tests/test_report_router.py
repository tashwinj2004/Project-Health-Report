"""
Tests for /report/* endpoints.
Uses session-scoped shared client/token to avoid Motor event-loop issues.
"""

import uuid
from unittest.mock import AsyncMock

import openpyxl
import pytest


@pytest.fixture(scope="module")
def tmp_xlsx(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("rep")
    p = str(tmp / "proj.xlsx")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Project Plan"
    ws.append(["Task Name", "% Complete"])
    ws.append(["Task A", 0.8])
    wb.save(p)
    return p


class TestReportRouter:
    def test_trigger_returns_202_and_job_id(self, shared_client, shared_headers, tmp_xlsx):
        from unittest.mock import patch
        with patch("backend.routers.report._run_pipeline", new=AsyncMock()):
            resp = shared_client.post(
                "/report/trigger",
                json={"project_id": "rr_proj", "file_path": tmp_xlsx},
                headers=shared_headers,
            )
        assert resp.status_code == 202, resp.text
        body = resp.json()
        assert "job_id" in body
        assert body["status"] == "pending"

    def test_trigger_without_auth_returns_401(self, shared_client, tmp_xlsx):
        resp = shared_client.post(
            "/report/trigger",
            json={"project_id": "x", "file_path": tmp_xlsx},
        )
        assert resp.status_code == 401

    def test_trigger_missing_fields_returns_422(self, shared_client, shared_headers):
        resp = shared_client.post("/report/trigger", json={}, headers=shared_headers)
        assert resp.status_code == 422

    def test_status_returns_job_doc(self, shared_client, shared_headers, tmp_xlsx):
        from unittest.mock import patch
        with patch("backend.routers.report._run_pipeline", new=AsyncMock()):
            trig = shared_client.post(
                "/report/trigger",
                json={"project_id": "rr_status_proj", "file_path": tmp_xlsx},
                headers=shared_headers,
            )
        job_id = trig.json()["job_id"]
        resp = shared_client.get(f"/report/status/{job_id}", headers=shared_headers)
        assert resp.status_code == 200
        assert resp.json()["job_id"] == job_id

    def test_status_unknown_job_returns_404(self, shared_client, shared_headers):
        resp = shared_client.get("/report/status/nonexistent-job-id", headers=shared_headers)
        assert resp.status_code == 404

    def test_result_no_report_returns_404(self, shared_client, shared_headers):
        resp = shared_client.get("/report/result/no_such_project_xyz", headers=shared_headers)
        assert resp.status_code == 404

    def test_download_no_file_returns_404(self, shared_client, shared_headers):
        resp = shared_client.get("/report/download/no_such_project_xyz", headers=shared_headers)
        assert resp.status_code == 404
