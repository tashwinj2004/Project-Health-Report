"""
Projects router — register, list, and upload Excel files for the scheduler.
"""

from __future__ import annotations

import os
import shutil
import uuid as _uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from backend.config import settings
from backend.database import COLLECTION_PROJECTS, get_database
from backend.dependencies import get_current_user
from backend.models import ProjectMetadata, UserInDB

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_and_register(
    file: UploadFile = File(..., description="Excel workbook (.xlsx)"),
    project_id: str = Form(..., description="Unique project key"),
    project_name: str = Form("", description="Human-readable project name"),
    db: AsyncIOMotorDatabase = Depends(get_database),
    _user: UserInDB = Depends(get_current_user),
):
    """
    Upload an Excel file and register the project in one step.
    The file is saved to DATA_DIR/{project_id}.xlsx on the server.
    """
    # Validate file type
    if not file.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only .xlsx and .xls files are accepted",
        )

    # Save to data directory
    os.makedirs(settings.data_dir, exist_ok=True)
    safe_name = f"{project_id}_{file.filename}"
    dest_path = os.path.join(settings.data_dir, safe_name)

    try:
        with open(dest_path, "wb") as f:
            shutil.copyfileobj(file.file, f)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save file: {exc}",
        )

    # Check for duplicate project_id
    existing = await db[COLLECTION_PROJECTS].find_one({"project_id": project_id})
    if existing:
        # Update the file path instead of erroring
        await db[COLLECTION_PROJECTS].update_one(
            {"project_id": project_id},
            {"$set": {"file_path": dest_path, "registered_at": datetime.utcnow().isoformat()}},
        )
        return {
            "message": "Project file updated",
            "project_id": project_id,
            "file_path": dest_path,
        }

    meta = ProjectMetadata(
        project_id=project_id,
        project_name=project_name or project_id,
        file_path=dest_path,
    )
    await db[COLLECTION_PROJECTS].insert_one(meta.model_dump(mode="json"))
    return {
        "message": "Project registered",
        "project_id": project_id,
        "file_path": dest_path,
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register_project(
    body: dict,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _user: UserInDB = Depends(get_current_user),
):
    """Register a project by providing a server-side file path (legacy / API use)."""
    project_id = body.get("project_id", "")
    project_name = body.get("project_name", project_id)
    file_path = body.get("file_path", "")

    if not project_id or not file_path:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="project_id and file_path are required",
        )

    existing = await db[COLLECTION_PROJECTS].find_one({"project_id": project_id})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project already registered",
        )

    meta = ProjectMetadata(
        project_id=project_id,
        project_name=project_name,
        file_path=file_path,
    )
    await db[COLLECTION_PROJECTS].insert_one(meta.model_dump(mode="json"))
    return {"message": "Project registered", "project_id": project_id}


@router.get("/list")
async def list_projects(
    db: AsyncIOMotorDatabase = Depends(get_database),
    _user: UserInDB = Depends(get_current_user),
):
    """List all registered active projects."""
    cursor = db[COLLECTION_PROJECTS].find({"is_active": True})
    docs = await cursor.to_list(length=100)
    for d in docs:
        d.pop("_id", None)
    return docs


@router.delete("/{project_id}", status_code=status.HTTP_200_OK)
async def deactivate_project(
    project_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _user: UserInDB = Depends(get_current_user),
):
    """Soft-delete a project (sets is_active=False)."""
    result = await db[COLLECTION_PROJECTS].update_one(
        {"project_id": project_id},
        {"$set": {"is_active": False}},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"message": f"Project '{project_id}' deactivated"}
