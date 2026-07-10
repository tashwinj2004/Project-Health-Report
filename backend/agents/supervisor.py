"""
SupervisorAgent — LCEL chain sequencing all four sub-agents.

Pipeline:
  DataExtractionAgent → RAGScoringAgent → ReasoningAgent
  → VerificationAgent → MongoDB save → PresentationGenerator
"""

from __future__ import annotations

import logging
import os
from datetime import datetime

from motor.motor_asyncio import AsyncIOMotorDatabase

from backend.agents.analytics import RAGScoringAgent
from backend.agents.parsers import DataExtractionAgent
from backend.agents.reasoning import ReasoningAgent
from backend.agents.verification import VerificationAgent
from backend.config import Settings, settings as default_settings
from backend.database import COLLECTION_HEALTH_REPORTS, get_database
from backend.models import HealthReport, ProjectData, RAGResult

logger = logging.getLogger(__name__)


class SupervisorAgent:
    """
    Orchestrates the full health-reporting pipeline for a single project.

    Parameters
    ----------
    config : Settings
        Injected settings; defaults to module singleton.
    db : AsyncIOMotorDatabase | None
        Injected database; if None, obtained from get_database().
    """

    def __init__(
        self,
        config: Settings = default_settings,
        db: AsyncIOMotorDatabase | None = None,
    ) -> None:
        self.config = config
        self._db = db
        self._extractor = DataExtractionAgent(config=config)
        self._scorer = RAGScoringAgent(config=config)
        self._reasoner = ReasoningAgent(config=config)
        self._verifier = VerificationAgent()

    @property
    def db(self) -> AsyncIOMotorDatabase:
        if self._db is None:
            self._db = get_database()
        return self._db

    async def run(self, project_id: str, file_path: str) -> HealthReport:
        """
        Execute the full pipeline and persist the resulting HealthReport.

        Steps
        -----
        1. Extract  → ProjectData  (with manager from resource column)
        2. Score    → RAGResult    (all rich metrics)
        3. Reason   → narrative    (structured HEALTH SUMMARY + KEY FINDINGS)
        4. Verify   → clean narrative (remove data leaks, cross-check numbers)
        5. Persist  → MongoDB health_reports
        6. Generate → Reveal.js presentation HTML + JSON
        """
        logger.info("SupervisorAgent: starting pipeline for project=%s", project_id)

        # Step 1 — Extract
        project_data: ProjectData = await self._extractor.run(
            project_path=file_path,
            project_id=project_id,
        )

        # Step 2 — Score
        rag_result: RAGResult = await self._scorer.run(project_data)

        # Step 3 — Reason
        raw_narrative: str = await self._reasoner.run(
            rag_result=rag_result,
            project_data=project_data,
        )

        # Step 4 — Verify & clean
        narrative, verification_issues = await self._verifier.run(raw_narrative, rag_result)
        if verification_issues:
            logger.info(
                "SupervisorAgent: verification found %d issue(s): %s",
                len(verification_issues), verification_issues
            )

        # Step 5 — Build report
        report = HealthReport(
            project_id=project_id,
            source_file=os.path.basename(file_path),
            rag_color=rag_result.rag_color,  # type: ignore[arg-type]
            metrics={
                # Core
                "slippage_days":          rag_result.slippage_days,
                "completion_rate":        rag_result.completion_rate,
                "active_blockers":        rag_result.active_blockers,
                "timeline_trajectory":    rag_result.timeline_trajectory,
                "metric_breakdown":       rag_result.metric_breakdown,
                "confidence":             rag_result.confidence,
                # Rich fields
                "manager_name":           rag_result.manager_name,
                "project_stage":          rag_result.project_stage,
                "velocity_deficit":       rag_result.velocity_deficit,
                "at_risk_tasks":          rag_result.at_risk_tasks,
                "tasks_on_hold":          rag_result.tasks_on_hold,
                "tasks_behind_schedule":  rag_result.tasks_behind_schedule,
                "max_delay_days":         rag_result.max_delay_days,
                "sentiment_score":        rag_result.sentiment_score,
                "sentiment_label":        rag_result.sentiment_label,
                "expected_completion_rate": rag_result.expected_completion_rate,
                # Trajectory chart data
                "trajectory_data":        rag_result.metric_breakdown.get("trajectory_data", []),
                "task_status_breakdown":  rag_result.metric_breakdown.get("task_status_breakdown", {}),
                # Verification
                "verification_issues":    verification_issues,
            },
            narrative=narrative,
            imputation_log=project_data.imputation_log,
            rag_result=rag_result,
        )

        # Step 6 — Persist to MongoDB
        try:
            await self.db[COLLECTION_HEALTH_REPORTS].insert_one(
                report.model_dump(mode="json")
            )
            logger.info(
                "SupervisorAgent: persisted report %s (rag=%s, manager=%s)",
                report.report_id, report.rag_color, rag_result.manager_name or "unknown",
            )
        except Exception as exc:
            logger.error("SupervisorAgent: failed to persist report — %s", exc)

        # Step 7 — Auto-generate presentation (.pptx + Reveal.js HTML)
        try:
            from backend.utils.pptx_generator import BusinessPPTXGenerator
            from backend.utils.presentation import PresentationGenerator
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            output_dir = os.path.join(base_dir, "vector_store", "outputs", project_id)
            # Generate business PPTX
            pptx_gen = BusinessPPTXGenerator()
            pptx_path = pptx_gen.generate([report], output_dir=output_dir)
            logger.info("SupervisorAgent: PPTX generated at %s", pptx_path)
            # Also keep HTML version
            html_gen = PresentationGenerator()
            html_gen.generate([report], output_dir=output_dir)
        except Exception as exc:
            logger.error("SupervisorAgent: presentation generation failed — %s", exc)

        return report
