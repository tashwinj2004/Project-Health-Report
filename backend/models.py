"""
Pydantic v2 data models shared across all backend components.
All models are immutable by default to prevent accidental mutation.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field


# ------------------------------------------------------------------ #
# Auth models
# ------------------------------------------------------------------ #


class UserCreate(BaseModel):
    """Payload for registering a new user."""

    username: str
    password: str


class UserInDB(BaseModel):
    """User document as stored in MongoDB (password is already hashed)."""

    id: str = Field(default_factory=lambda: str(uuid4()))
    username: str
    hashed_password: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    is_active: bool = True
    role: str = "viewer"  # "admin" or "viewer"


class Token(BaseModel):
    """JWT access token response."""

    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    """Decoded JWT payload."""

    username: Optional[str] = None


# ------------------------------------------------------------------ #
# Project / task models
# ------------------------------------------------------------------ #


class TaskRow(BaseModel):
    """
    A single task row extracted from an Excel project plan.
    data_quality tracks how trustworthy each field is.
    """

    task_id: str = Field(default_factory=lambda: str(uuid4()))
    task_name: str
    baseline_start: Optional[date] = None
    baseline_finish: Optional[date] = None
    actual_start: Optional[date] = None
    actual_finish: Optional[date] = None
    pct_complete: Optional[float] = None  # 0.0 – 1.0
    blocker_comment: Optional[str] = None
    resource: Optional[str] = None          # assigned resource / manager name
    data_quality: Literal["clean", "imputed", "fallback"] = "clean"


class ProjectMetadata(BaseModel):
    """Lightweight project registration record stored in MongoDB."""

    project_id: str
    project_name: str
    file_path: str
    registered_at: datetime = Field(default_factory=datetime.utcnow)
    is_active: bool = True


class ProjectData(BaseModel):
    """Full parsed project data returned by DataExtractionAgent."""

    project_id: str
    project_name: str
    source_file: str
    tasks: List[TaskRow] = Field(default_factory=list)
    imputation_log: List[str] = Field(default_factory=list)
    parsed_at: datetime = Field(default_factory=datetime.utcnow)
    manager_name: Optional[str] = None      # extracted from resource column if present


# ------------------------------------------------------------------ #
# RAG scoring models
# ------------------------------------------------------------------ #


class RAGResult(BaseModel):
    """Output of the RAG scoring pipeline for a single project."""

    project_id: str
    rag_color: Literal["GREEN", "AMBER", "RED"]
    slippage_days: int
    completion_rate: float
    active_blockers: List[str] = Field(default_factory=list)
    timeline_trajectory: str
    metric_breakdown: Dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(ge=0.0, le=1.0)
    threshold_applied: Dict[str, Any] = Field(default_factory=dict)
    scored_at: datetime = Field(default_factory=datetime.utcnow)

    # ── Rich fields shown in the dashboard card ──────────────────────
    manager_name: Optional[str] = None          # extracted from Excel summary sheet
    project_stage: Optional[str] = None         # e.g. "Configuration and Build phase"
    velocity_deficit: Optional[float] = None    # actual_completion - expected, e.g. -0.124
    at_risk_tasks: int = 0                       # tasks with blocker or 0 % complete
    tasks_on_hold: int = 0                       # tasks explicitly marked on hold
    tasks_behind_schedule: int = 0              # tasks where actual > baseline finish
    max_delay_days: int = 0                     # worst single-task slippage
    sentiment_score: Optional[float] = None    # 0.0–1.0 derived from blocker text
    sentiment_label: str = "Neutral"           # GREEN / AMBER / RED label text
    expected_completion_rate: Optional[float] = None  # from plan baseline


# ------------------------------------------------------------------ #
# Health report model
# ------------------------------------------------------------------ #


class HealthReport(BaseModel):
    """
    Full health report document — persisted to MongoDB health_reports collection.
    """

    report_id: str = Field(default_factory=lambda: str(uuid4()))
    project_id: str
    source_file: Optional[str] = None          # original filename shown in footer
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    rag_color: Literal["GREEN", "AMBER", "RED"]
    metrics: Dict[str, Any] = Field(default_factory=dict)
    narrative: str = ""
    imputation_log: List[str] = Field(default_factory=list)
    rag_result: Optional[RAGResult] = None


# ------------------------------------------------------------------ #
# Presentation model
# ------------------------------------------------------------------ #


class SlidePayload(BaseModel):
    """Single slide in a presentation deck."""

    title: str
    bullets: List[str] = Field(default_factory=list)
    speaker_notes: str = ""


class PresentationDoc(BaseModel):
    """Full presentation document (companion JSON to Reveal.js HTML)."""

    project_id: str
    generated_at: datetime = Field(default_factory=datetime.utcnow)
    slides: List[SlidePayload] = Field(default_factory=list)


# ------------------------------------------------------------------ #
# Job / scheduler models
# ------------------------------------------------------------------ #


class JobStatus(BaseModel):
    """Async job tracking document stored in MongoDB jobs collection."""

    job_id: str = Field(default_factory=lambda: str(uuid4()))
    project_id: str
    file_path: str
    status: Literal["pending", "running", "completed", "failed"] = "pending"
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    error_message: Optional[str] = None
