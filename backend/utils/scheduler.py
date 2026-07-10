"""
ReportScheduler — async interval-based scheduler that auto-triggers
the full pipeline for all registered projects.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from backend.config import Settings, settings as default_settings
from backend.database import (
    COLLECTION_PROJECTS,
    COLLECTION_SCHEDULER_LOGS,
    get_database,
)

logger = logging.getLogger(__name__)


class ReportScheduler:
    """
    Wraps APScheduler with start/stop lifecycle methods.

    Parameters
    ----------
    config : Settings
        Injected settings; defaults to module singleton.
    """

    def __init__(self, config: Settings = default_settings) -> None:
        self.config = config
        self._scheduler = AsyncIOScheduler()
        self._last_run_results: List[Dict[str, Any]] = []
        self._next_run: Optional[datetime] = None

        self._scheduler.add_job(
            func=self._tick,
            trigger=IntervalTrigger(minutes=config.scheduler_interval_minutes),
            id="report_scheduler",
            replace_existing=True,
        )

    def start(self) -> None:
        if not self._scheduler.running:
            self._scheduler.start()
            job = self._scheduler.get_job("report_scheduler")
            if job:
                try:
                    self._next_run = getattr(job, "next_run_time", None)
                except Exception:
                    pass
            logger.info(
                "ReportScheduler started (interval=%d min, next=%s)",
                self.config.scheduler_interval_minutes,
                self._next_run,
            )

    def stop(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)
            logger.info("ReportScheduler stopped")

    async def _tick(self) -> None:
        """Called by APScheduler on each interval tick."""
        logger.info("ReportScheduler: tick at %s", datetime.utcnow().isoformat())
        db = get_database()

        # Fetch all active projects
        cursor = db[COLLECTION_PROJECTS].find({"is_active": True})
        projects = await cursor.to_list(length=200)

        results: List[Dict[str, Any]] = []

        for proj in projects:
            project_id = proj.get("project_id", "unknown")
            file_path = proj.get("file_path", "")
            outcome: Dict[str, Any] = {
                "project_id": project_id,
                "timestamp": datetime.utcnow().isoformat(),
                "status": "unknown",
            }
            try:
                from backend.agents.supervisor import SupervisorAgent
                agent = SupervisorAgent(config=self.config, db=db)
                report = await agent.run(project_id=project_id, file_path=file_path)
                outcome["status"] = "completed"
                outcome["rag_color"] = report.rag_color
            except Exception as exc:
                logger.error(
                    "ReportScheduler: pipeline failed for %s — %s", project_id, exc
                )
                outcome["status"] = "failed"
                outcome["error"] = str(exc)

            results.append(outcome)

        # Persist log
        if results:
            await db[COLLECTION_SCHEDULER_LOGS].insert_one(
                {
                    "run_at": datetime.utcnow().isoformat(),
                    "results": results,
                }
            )

        self._last_run_results = results

        # Update next run time
        try:
            job = self._scheduler.get_job("report_scheduler")
            if job:
                self._next_run = getattr(job, "next_run_time", None)
        except Exception:
            pass

        logger.info(
            "ReportScheduler: tick complete — %d project(s) processed", len(results)
        )

    @property
    def status(self) -> Dict[str, Any]:
        return {
            "running": self._scheduler.running,
            "next_run": self._next_run.isoformat() if self._next_run else None,
            "last_run_results": self._last_run_results,
        }
