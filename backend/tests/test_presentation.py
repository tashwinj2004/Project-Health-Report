"""
Tests for backend/utils/presentation.py
Two synthetic reports → assert HTML and JSON outputs.
"""

import json
import os
from datetime import datetime

import pytest

from backend.models import HealthReport
from backend.utils.presentation import PresentationGenerator


@pytest.fixture(scope="module")
def sample_reports():
    return [
        HealthReport(
            project_id="plan_b",
            rag_color="RED",
            metrics={
                "slippage_days": 18,
                "completion_rate": 0.45,
                "active_blockers": ["Vendor delay", "Resource gap"],
                "timeline_trajectory": "DETERIORATING",
                "confidence": 0.7,
            },
            narrative=(
                "Project Plan B is critically behind schedule. "
                "Immediate executive intervention is required to address "
                "the vendor delay and resource constraints."
            ),
        ),
        HealthReport(
            project_id="s2p",
            rag_color="GREEN",
            metrics={
                "slippage_days": 2,
                "completion_rate": 0.92,
                "active_blockers": [],
                "timeline_trajectory": "IMPROVING",
                "confidence": 0.95,
            },
            narrative="S2P project is on track with excellent velocity.",
        ),
    ]


@pytest.fixture(scope="module")
def generated_outputs(sample_reports, tmp_path_factory):
    tmp = str(tmp_path_factory.mktemp("pres"))
    gen = PresentationGenerator()
    html_path, json_path = gen.generate(sample_reports, output_dir=tmp)
    return html_path, json_path


class TestPresentationGenerator:
    def test_html_file_exists(self, generated_outputs):
        html_path, _ = generated_outputs
        assert os.path.exists(html_path)

    def test_json_file_exists(self, generated_outputs):
        _, json_path = generated_outputs
        assert os.path.exists(json_path)

    def test_html_contains_executive_summary(self, generated_outputs):
        html_path, _ = generated_outputs
        with open(html_path, encoding="utf-8") as f:
            content = f.read()
        assert "Executive Summary" in content

    def test_html_contains_rag_badge(self, generated_outputs):
        html_path, _ = generated_outputs
        with open(html_path, encoding="utf-8") as f:
            content = f.read()
        assert "rag-badge" in content

    def test_html_contains_reveal_js(self, generated_outputs):
        html_path, _ = generated_outputs
        with open(html_path, encoding="utf-8") as f:
            content = f.read()
        assert "reveal.js" in content.lower()

    def test_json_has_at_least_5_slides(self, generated_outputs):
        _, json_path = generated_outputs
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
        assert len(data["slides"]) >= 5

    def test_json_slide_structure(self, generated_outputs):
        _, json_path = generated_outputs
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
        for slide in data["slides"]:
            assert "title" in slide
            assert "bullets" in slide
            assert "speaker_notes" in slide

    def test_json_has_project_id(self, generated_outputs, sample_reports):
        _, json_path = generated_outputs
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
        assert data["project_id"] == sample_reports[0].project_id

    def test_red_project_in_risks_slide(self, generated_outputs):
        _, json_path = generated_outputs
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
        risk_slide = next(
            (s for s in data["slides"] if "Risk" in s["title"]), None
        )
        assert risk_slide is not None
        combined = " ".join(risk_slide["bullets"])
        assert "plan_b" in combined.lower() or "RED" in combined
