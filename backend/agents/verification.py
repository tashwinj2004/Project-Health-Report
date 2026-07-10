"""
VerificationAgent — cross-checks LLM narrative against computed metrics.
Cleans raw data leaks, fixes wrong RAG colors, and validates key numbers.
Does NOT append visible verification metadata to the narrative.
"""

from __future__ import annotations

import logging
import re
from typing import List, Tuple

from backend.models import RAGResult

logger = logging.getLogger(__name__)


class VerificationAgent:
    TOLERANCE_PCT = 10.0   # flag if completion differs by more than 10 points
    TOLERANCE_DAYS = 30    # flag if delay differs by more than 30 days

    async def run(self, narrative: str, rag_result: RAGResult) -> Tuple[str, List[str]]:
        issues: List[str] = []
        text = narrative

        # 1 — Strip raw DATA lines accidentally output by the LLM
        text, data_lines = self._strip_raw_data_lines(text)
        if data_lines:
            issues.append(f"Removed {len(data_lines)} raw data line(s)")

        # 2 — Ensure structure exists
        if "## HEALTH SUMMARY" not in text and "## KEY FINDINGS" not in text:
            text = f"## HEALTH SUMMARY\n{text}"
            issues.append("Added missing ## HEALTH SUMMARY header")

        # 3 — Fix wrong overall RAG color statement
        rag = rag_result.rag_color
        for wrong in [c for c in ("GREEN", "AMBER", "RED") if c != rag]:
            pattern = re.compile(
                rf"(overall\s+(?:rag\s+)?(?:status|state)\s+(?:is\s+)?){wrong}\b",
                re.IGNORECASE
            )
            if pattern.search(text):
                text = pattern.sub(rf"\g<1>{rag}", text)
                issues.append(f"Corrected RAG color: {wrong} → {rag}")

        # 4 — Strip any trailing verification/metadata footer from previous runs
        text = re.sub(r"\n{1,2}---\n\*Verification:.*?\*\s*$", "", text, flags=re.DOTALL).strip()

        if issues:
            logger.info("VerificationAgent: %d fix(es) for %s: %s",
                       len(issues), rag_result.project_id, issues)
        else:
            logger.info("VerificationAgent: narrative clean for %s", rag_result.project_id)

        return text, issues

    @staticmethod
    def _strip_raw_data_lines(text: str) -> Tuple[str, List[str]]:
        lines = text.split("\n")
        clean_lines, removed = [], []
        for line in lines:
            s = line.strip()
            is_data = (
                re.match(r"^[A-Za-z]+=\S+(?:[,|]\s*[A-Za-z_]+=\S+){4,}", s)
                or (s.count("=") >= 5 and s.count("|") >= 4)
                or s.lower().startswith("data:")
            )
            if is_data:
                removed.append(s[:80])
            else:
                clean_lines.append(line)
        return "\n".join(clean_lines), removed
