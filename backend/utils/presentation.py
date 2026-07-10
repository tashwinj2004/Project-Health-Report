"""
PresentationGenerator — produces a 5-7 slide Reveal.js HTML deck
and a companion presentation.json from a list of HealthReport objects.

Design contract:
  - All output saved to vector_store/outputs/{project_id}/
  - Replacing Reveal.js with another renderer = swap the Jinja2 template only.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Tuple

from jinja2 import Environment, FileSystemLoader

from backend.models import HealthReport, PresentationDoc, SlidePayload

logger = logging.getLogger(__name__)

_TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "templates")


class PresentationGenerator:
    """
    Generates executive slide decks from health reports.
    """

    def generate(
        self,
        reports: List[HealthReport],
        output_dir: str,
    ) -> Tuple[str, str]:
        """
        Build the Reveal.js HTML and companion JSON.

        Parameters
        ----------
        reports : list[HealthReport]
            One or more health reports (first is the "primary" project).
        output_dir : str
            Directory to write output files into.

        Returns
        -------
        (html_path, json_path)
        """
        os.makedirs(output_dir, exist_ok=True)

        slides_data = self._build_slides(reports)
        doc = PresentationDoc(
            project_id=reports[0].project_id if reports else "unknown",
            slides=slides_data,
        )

        # ── JSON ────────────────────────────────────────────────────────
        json_path = os.path.join(output_dir, "presentation.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(doc.model_dump(mode="json"), f, indent=2, default=str)

        # ── HTML (Reveal.js via Jinja2) ─────────────────────────────────
        env = Environment(loader=FileSystemLoader(_TEMPLATE_DIR), autoescape=True)
        template = env.get_template("presentation.html.j2")

        # Enrich slide dicts with extra keys the template uses
        tpl_slides = []
        for s in slides_data:
            sd = s.model_dump()
            sd["rag_color"] = self._extract_rag_color(s, reports)
            sd["metrics"] = self._extract_metrics(s, reports)
            tpl_slides.append(sd)

        html_content = template.render(
            title=f"Project Health Report — {doc.project_id}",
            slides=tpl_slides,
        )
        html_path = os.path.join(output_dir, "presentation.html")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        logger.info(
            "PresentationGenerator: wrote %d slides to %s",
            len(slides_data),
            output_dir,
        )
        return html_path, json_path

    # ------------------------------------------------------------------ #
    # Slide builders
    # ------------------------------------------------------------------ #

    def _build_slides(self, reports: List[HealthReport]) -> List[SlidePayload]:
        slides: List[SlidePayload] = []

        primary = reports[0] if reports else None

        # Slide 1 — Executive Summary
        slides.append(SlidePayload(
            title="Executive Summary",
            bullets=self._exec_summary_bullets(reports),
            speaker_notes="Overview of all active projects and their current RAG status.",
        ))

        # Slide 2 — Macro Portfolio Trends
        slides.append(SlidePayload(
            title="Macro Portfolio Trends",
            bullets=self._portfolio_trend_bullets(reports),
            speaker_notes="High-level completion and slippage trends across the portfolio.",
        ))

        # Slide 3 — Emerging Risks
        slides.append(SlidePayload(
            title="Emerging Risks",
            bullets=self._risk_bullets(reports),
            speaker_notes="Projects with deteriorating trajectory or RED status.",
        ))

        # Slide 4 — Deep-Dive: Blockers
        slides.append(SlidePayload(
            title="Deep-Dive: Active Blockers",
            bullets=self._blocker_bullets(reports),
            speaker_notes="All active blockers requiring executive attention.",
        ))

        # Slide 5 — Strategic Actions
        slides.append(SlidePayload(
            title="Strategic Actions & Recommendations",
            bullets=self._action_bullets(reports),
            speaker_notes="Recommended immediate actions for programme leadership.",
        ))

        # Slide 6 — Narrative (if available)
        if primary and primary.narrative:
            narrative_bullets = [
                line.strip()
                for line in primary.narrative.split("\n")
                if line.strip()
            ][:6]
            slides.append(SlidePayload(
                title="Programme Narrative",
                bullets=narrative_bullets,
                speaker_notes="Full narrative available in the health report document.",
            ))

        # Slide 7 — Appendix: Raw Metrics
        slides.append(SlidePayload(
            title="Appendix: Raw Metrics",
            bullets=self._raw_metrics_bullets(reports),
            speaker_notes="Detailed per-project metrics for reference.",
        ))

        return slides

    # ------------------------------------------------------------------ #
    # Bullet helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _exec_summary_bullets(reports: List[HealthReport]) -> List[str]:
        bullets = []
        color_counts: Dict[str, int] = {"GREEN": 0, "AMBER": 0, "RED": 0}
        for r in reports:
            color_counts[r.rag_color] = color_counts.get(r.rag_color, 0) + 1
        bullets.append(f"Total projects reviewed: {len(reports)}")
        for color, cnt in color_counts.items():
            if cnt:
                bullets.append(f"{color}: {cnt} project(s)")
        return bullets

    @staticmethod
    def _portfolio_trend_bullets(reports: List[HealthReport]) -> List[str]:
        bullets = []
        for r in reports:
            m = r.metrics
            slip = m.get("slippage_days", 0)
            rate = m.get("completion_rate", 0.0)
            traj = m.get("timeline_trajectory", "STABLE")
            bullets.append(
                f"{r.project_id}: {rate:.0%} complete, {slip}d slippage, {traj}"
            )
        return bullets or ["No data available"]

    @staticmethod
    def _risk_bullets(reports: List[HealthReport]) -> List[str]:
        bullets = []
        for r in reports:
            if r.rag_color in ("RED", "AMBER"):
                traj = r.metrics.get("timeline_trajectory", "STABLE")
                bullets.append(f"{r.project_id} [{r.rag_color}]: trajectory {traj}")
        return bullets or ["No significant risks at this time"]

    @staticmethod
    def _blocker_bullets(reports: List[HealthReport]) -> List[str]:
        bullets = []
        for r in reports:
            blockers = r.metrics.get("active_blockers", [])
            for b in blockers[:3]:  # max 3 per project
                bullets.append(f"[{r.project_id}] {b}")
        return bullets or ["No active blockers"]

    @staticmethod
    def _action_bullets(reports: List[HealthReport]) -> List[str]:
        bullets = []
        for r in reports:
            if r.rag_color == "RED":
                bullets.append(f"URGENT — {r.project_id}: escalate blockers immediately")
            elif r.rag_color == "AMBER":
                bullets.append(f"MONITOR — {r.project_id}: review weekly until GREEN")
        if not bullets:
            bullets.append("All projects within acceptable parameters — maintain current pace")
        return bullets

    @staticmethod
    def _raw_metrics_bullets(reports: List[HealthReport]) -> List[str]:
        bullets = []
        for r in reports:
            m = r.metrics
            bullets.append(
                f"{r.project_id}: slip={m.get('slippage_days', 0)}d, "
                f"completion={m.get('completion_rate', 0):.1%}, "
                f"blockers={len(m.get('active_blockers', []))}, "
                f"confidence={m.get('confidence', 1.0):.0%}"
            )
        return bullets or ["No data"]

    @staticmethod
    def _extract_rag_color(slide: SlidePayload, reports: List[HealthReport]) -> str:
        """Return RAG color for the primary project on executive summary slide."""
        if slide.title == "Executive Summary" and reports:
            return reports[0].rag_color
        return ""

    @staticmethod
    def _extract_metrics(
        slide: SlidePayload, reports: List[HealthReport]
    ) -> Dict[str, Any]:
        """Inject metric cards for the portfolio trends slide."""
        if slide.title == "Macro Portfolio Trends" and reports:
            r = reports[0]
            m = r.metrics
            return {
                "Slippage": f"{m.get('slippage_days', 0)}d",
                "Completion": f"{m.get('completion_rate', 0):.0%}",
                "Blockers": str(len(m.get("active_blockers", []))),
            }
        return {}
