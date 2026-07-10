"""
Scheduler status endpoint.
"""

from fastapi import APIRouter, Request

router = APIRouter(prefix="/scheduler", tags=["scheduler"])


@router.get("/status")
async def scheduler_status(request: Request):
    """Return current scheduler status and last-run results."""
    scheduler = getattr(request.app.state, "scheduler", None)
    if scheduler is None:
        return {"running": False, "next_run": None, "last_run_results": []}
    return scheduler.status
