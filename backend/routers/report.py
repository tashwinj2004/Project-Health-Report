"""
Report router — trigger, status, result, and slide-download endpoints.
All endpoints require JWT authentication.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import FileResponse
from motor.motor_asyncio import AsyncIOMotorDatabase

from backend.database import (
    COLLECTION_HEALTH_REPORTS,
    COLLECTION_JOBS,
    get_database,
)
from backend.dependencies import get_current_user
from backend.models import HealthReport, JobStatus, UserInDB

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/report", tags=["report"])


# ------------------------------------------------------------------ #
# Background task runner
# ------------------------------------------------------------------ #

async def _run_pipeline(
    job_id: str,
    project_id: str,
    file_path: str,
    db: AsyncIOMotorDatabase,
) -> None:
    """Background task: run supervisor and update job status in MongoDB."""
    from backend.config import settings
    from backend.agents.supervisor import SupervisorAgent

    # Mark running
    await db[COLLECTION_JOBS].update_one(
        {"job_id": job_id},
        {"$set": {"status": "running", "updated_at": datetime.utcnow().isoformat()}},
    )

    try:
        agent = SupervisorAgent(config=settings, db=db)
        await agent.run(project_id=project_id, file_path=file_path)

        await db[COLLECTION_JOBS].update_one(
            {"job_id": job_id},
            {"$set": {"status": "completed", "updated_at": datetime.utcnow().isoformat()}},
        )
        logger.info("Job %s completed for project %s", job_id, project_id)
    except Exception as exc:
        logger.error("Job %s failed: %s", job_id, exc)
        await db[COLLECTION_JOBS].update_one(
            {"job_id": job_id},
            {
                "$set": {
                    "status": "failed",
                    "error_message": str(exc),
                    "updated_at": datetime.utcnow().isoformat(),
                }
            },
        )


# ------------------------------------------------------------------ #
# Endpoints
# ------------------------------------------------------------------ #


@router.post("/trigger", status_code=status.HTTP_202_ACCEPTED)
async def trigger_report(
    body: dict,
    background_tasks: BackgroundTasks,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _user: UserInDB = Depends(get_current_user),
):
    """
    Trigger a new health-report pipeline run.
    Body: {"project_id": str, "file_path": str}
    Returns: {"job_id": str, "status": "pending"}
    """
    project_id: str = body.get("project_id", "")
    file_path: str = body.get("file_path", "")

    if not project_id or not file_path:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="project_id and file_path are required",
        )

    job_id = str(uuid.uuid4())
    job = JobStatus(
        job_id=job_id,
        project_id=project_id,
        file_path=file_path,
        status="pending",
    )
    await db[COLLECTION_JOBS].insert_one(job.model_dump(mode="json"))

    background_tasks.add_task(_run_pipeline, job_id, project_id, file_path, db)

    return {"job_id": job_id, "status": "pending"}


@router.get("/status/{job_id}")
async def get_job_status(
    job_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _user: UserInDB = Depends(get_current_user),
):
    """Return the current status of a triggered job."""
    doc = await db[COLLECTION_JOBS].find_one({"job_id": job_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Job not found")
    doc.pop("_id", None)
    return doc


@router.get("/result/{project_id}")
async def get_latest_result(
    project_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _user: UserInDB = Depends(get_current_user),
):
    """Return the latest HealthReport for a project."""
    cursor = db[COLLECTION_HEALTH_REPORTS].find(
        {"project_id": project_id}
    ).sort("timestamp", -1).limit(1)
    docs = await cursor.to_list(length=1)
    if not docs:
        raise HTTPException(status_code=404, detail="No report found for this project")
    doc = docs[0]
    doc.pop("_id", None)
    return doc


@router.get("/portfolio/download")
async def download_portfolio(
    db: AsyncIOMotorDatabase = Depends(get_database),
    _user: UserInDB = Depends(get_current_user),
):
    """Generate and return the cross-project portfolio synthesis .pptx."""
    import os
    from backend.database import COLLECTION_PROJECTS
    from backend.models import HealthReport

    # Fetch all active projects
    cursor = db[COLLECTION_PROJECTS].find({"is_active": True})
    projects = await cursor.to_list(length=100)

    # Load latest report for each project
    reports = []
    for p in projects:
        pid = p.get("project_id", "")
        cursor2 = db[COLLECTION_HEALTH_REPORTS].find(
            {"project_id": pid}
        ).sort("timestamp", -1).limit(1)
        docs = await cursor2.to_list(length=1)
        if docs:
            doc = docs[0]; doc.pop("_id", None)
            try:
                reports.append(HealthReport(**doc))
            except Exception:
                pass

    if not reports:
        raise HTTPException(status_code=404,
            detail="No reports found. Generate reports for your projects first.")

    # Generate portfolio PPTX
    from backend.utils.portfolio_pptx import PortfolioPPTXGenerator
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    output_dir = os.path.join(base_dir, "vector_store", "outputs", "portfolio")
    gen = PortfolioPPTXGenerator()
    pptx_path = gen.generate(reports, output_dir=output_dir)

    return FileResponse(
        pptx_path,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename="zycus_portfolio_synthesis.pptx",
    )


@router.get("/download/{project_id}")
async def download_slides(
    project_id: str,
    _user: UserInDB = Depends(get_current_user),
):
    """Return the latest .pptx presentation for a project."""
    import os
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    # Prefer PPTX, fall back to HTML
    pptx_path = os.path.join(base_dir, "vector_store", "outputs", project_id, "presentation.pptx")
    html_path = os.path.join(base_dir, "vector_store", "outputs", project_id, "presentation.html")
    if os.path.exists(pptx_path):
        return FileResponse(
            pptx_path,
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            filename=f"{project_id}_health_report.pptx",
        )
    elif os.path.exists(html_path):
        return FileResponse(html_path, media_type="text/html",
                            filename=f"{project_id}_health_report.html")
    raise HTTPException(
        status_code=404,
        detail=f"Presentation not yet generated for '{project_id}'. Trigger a report first.",
    )
