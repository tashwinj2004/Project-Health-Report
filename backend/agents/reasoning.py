"""
ReasoningAgent — Groq-powered narrative generator.

Produces a structured ## HEALTH SUMMARY + ## KEY FINDINGS & RECOMMENDATIONS
report from all rich metrics. Retries on rate-limit with exponential backoff.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from backend.config import Settings, settings as default_settings
from backend.models import ProjectData, RAGResult

logger = logging.getLogger(__name__)


class ReasoningAgent:
    """
    Generates a structured health narrative from RAG scoring results.

    Parameters
    ----------
    config : Settings
        Injected settings; defaults to module singleton.
    """

    MAX_RETRIES = 3
    BASE_BACKOFF = 2  # seconds

    def __init__(self, config: Settings = default_settings) -> None:
        self.config = config

    def _get_llm(self, use_backup: bool = False):
        """Return a ChatGroq instance. Uses backup key if use_backup=True."""
        from langchain_groq import ChatGroq
        api_key = (
            self.config.groq_api_key_backup
            if use_backup and self.config.groq_api_key_backup
            else self.config.groq_api_key
        )
        return ChatGroq(
            model=self.config.groq_model_name,
            api_key=api_key,
            temperature=0.3,
        )

    async def run(
        self,
        rag_result: RAGResult,
        project_data: Optional[ProjectData] = None,
    ) -> str:
        """
        Generate a structured narrative string.
        Tries primary key first, then backup key, then returns fallback.
        """
        prompt = self.config.reasoning_prompt_template.format(
            project_id=rag_result.project_id,
            manager_name=rag_result.manager_name or "Not specified",
            project_stage=rag_result.project_stage or "Not specified",
            rag_color=rag_result.rag_color,
            completion_rate_pct=f"{rag_result.completion_rate * 100:.1f}",
            expected_rate_pct=f"{(rag_result.expected_completion_rate or rag_result.completion_rate) * 100:.1f}",
            velocity_deficit_pct=f"{(rag_result.velocity_deficit or 0.0) * 100:.1f}",
            slippage_days=rag_result.slippage_days,
            max_delay_days=rag_result.max_delay_days,
            tasks_behind_schedule=rag_result.tasks_behind_schedule,
            at_risk_tasks=rag_result.at_risk_tasks,
            tasks_on_hold=rag_result.tasks_on_hold,
            active_blockers=(
                ", ".join(rag_result.active_blockers[:5]) if rag_result.active_blockers else "None"
            ),
            timeline_trajectory=rag_result.timeline_trajectory,
            sentiment_score=f"{rag_result.sentiment_score:.2f}" if rag_result.sentiment_score is not None else "N/A",
            sentiment_label=rag_result.sentiment_label,
            imputation_log=(
                "; ".join(project_data.imputation_log[:3])
                if project_data and project_data.imputation_log
                else "None"
            ),
        )

        # Try primary key, then backup key
        keys_to_try = [False]  # False = primary
        if self.config.groq_api_key_backup:
            keys_to_try.append(True)  # True = backup

        last_rate_limit_wait = 0

        for use_backup in keys_to_try:
            llm = self._get_llm(use_backup=use_backup)
            key_label = "backup" if use_backup else "primary"

            for attempt in range(self.MAX_RETRIES):
                try:
                    from langchain_core.messages import HumanMessage
                    response = await llm.ainvoke([HumanMessage(content=prompt)])
                    narrative = response.content.strip()
                    logger.info(
                        "ReasoningAgent: generated %d-char narrative for %s (key=%s)",
                        len(narrative), rag_result.project_id, key_label,
                    )
                    return narrative
                except Exception as exc:
                    err_str = str(exc).lower()
                    is_rate_limit = "rate" in err_str or "429" in err_str or "limit" in err_str
                    is_bad_key = "401" in err_str or "decommissioned" in err_str

                    if is_bad_key:
                        logger.warning("ReasoningAgent: key error (%s key) — %s", key_label, exc)
                        break
                    elif is_rate_limit:
                        import re as _re
                        wait_secs = 0
                        # Handle "Xm Y.Zs", "Xs", "Xm" formats
                        m_full  = _re.search(r"try again in (\d+)m([\d.]+)s", str(exc))
                        m_min   = _re.search(r"try again in (\d+)m\b", str(exc))
                        m_sec   = _re.search(r"try again in ([\d.]+)s\b", str(exc))
                        if m_full:
                            wait_secs = int(m_full.group(1)) * 60 + float(m_full.group(2))
                        elif m_min:
                            wait_secs = int(m_min.group(1)) * 60
                        elif m_sec:
                            wait_secs = float(m_sec.group(1))
                        wait_secs = min(wait_secs, 25)  # cap at 25s
                        if attempt < self.MAX_RETRIES - 1 and wait_secs < 20:
                            sleep_for = max(float(wait_secs), 4.0)
                            logger.warning("ReasoningAgent: rate-limit on %s key, waiting %.0fs", key_label, sleep_for)
                            await asyncio.sleep(sleep_for)
                        else:
                            logger.warning("ReasoningAgent: rate-limit on %s key, trying next", key_label)
                            break
                    else:
                        logger.error("ReasoningAgent: failed on %s key — %s", key_label, exc)
                        break

        logger.error("ReasoningAgent: all keys exhausted, using fallback narrative")
        return self._fallback_narrative(rag_result)

    @staticmethod
    def _fallback_narrative(rag_result: RAGResult) -> str:
        manager = rag_result.manager_name or "the project manager"
        stage = rag_result.project_stage or "current phase"
        deficit_pct = f"{abs((rag_result.velocity_deficit or 0.0) * 100):.1f}"
        sign = "behind" if (rag_result.velocity_deficit or 0) < 0 else "ahead of"

        return (
            f"## HEALTH SUMMARY\n"
            f"The {rag_result.project_id} project is currently at a **{rag_result.rag_color}** "
            f"overall RAG status. The project is in the {stage} stage at "
            f"{rag_result.completion_rate * 100:.1f}% completion, which is {deficit_pct}% "
            f"{sign} the expected pace. The maximum schedule delay recorded is "
            f"{rag_result.max_delay_days} days, with {rag_result.tasks_behind_schedule} tasks "
            f"behind schedule and {rag_result.at_risk_tasks} tasks classified as at-risk.\n\n"
            f"## KEY FINDINGS & RECOMMENDATIONS\n"
            f"* Schedule variance indicates {rag_result.tasks_behind_schedule} tasks are behind "
            f"schedule with a maximum delay of {rag_result.max_delay_days} days, requiring "
            f"urgent mitigation to get the project back on track.\n"
            f"* Task velocity is at {rag_result.completion_rate * 100:.1f}% against an expected "
            f"{(rag_result.expected_completion_rate or rag_result.completion_rate) * 100:.1f}%, "
            f"representing a {deficit_pct}% velocity deficit.\n"
            f"* {rag_result.at_risk_tasks} at-risk tasks and {rag_result.tasks_on_hold} tasks on "
            f"hold pose a significant threat to the project timeline and require immediate review.\n"
            f"* It is recommended that {manager} conducts a thorough review of critical path "
            f"tasks and prioritises removal of blockers to restore schedule adherence.\n"
            f"* {'Escalate to senior stakeholders immediately given RED status.' if rag_result.rag_color == 'RED' else 'Monitor weekly and escalate if trajectory does not improve within the next sprint.'}"
        )
