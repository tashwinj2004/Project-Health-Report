"""
Tests for backend/config.py
Validates that all required settings load without KeyError and have sensible defaults.
"""

import pytest
from backend.config import Settings, settings


class TestSettingsLoad:
    """Settings must load cleanly from the .env file."""

    def test_settings_instance(self):
        """Module-level singleton is a Settings instance."""
        assert isinstance(settings, Settings)

    def test_groq_api_key_present(self):
        assert settings.groq_api_key, "GROQ_API_KEY must not be empty"

    def test_mongodb_atlas_uri_present(self):
        assert settings.mongodb_atlas_uri, "MONGODB_ATLAS_URI must not be empty"

    def test_mongodb_db_name(self):
        assert settings.mongodb_db_name  # non-empty string

    def test_data_dir(self):
        assert settings.data_dir  # non-empty

    def test_faiss_index_path(self):
        assert settings.faiss_index_path  # non-empty

    def test_app_host(self):
        assert settings.app_host  # non-empty

    def test_app_port(self):
        assert isinstance(settings.app_port, int)
        assert settings.app_port > 0

    def test_scheduler_interval(self):
        assert isinstance(settings.scheduler_interval_minutes, int)
        assert settings.scheduler_interval_minutes > 0

    def test_jwt_fields(self):
        assert settings.jwt_algorithm == "HS256"
        assert isinstance(settings.jwt_expire_minutes, int)
        assert settings.jwt_expire_minutes > 0

    def test_groq_model_name(self):
        assert settings.groq_model_name, "GROQ_MODEL_NAME must not be empty"
        assert settings.groq_model_name.startswith("llama"), "Must use a Llama model"

    def test_embeddings_model_name(self):
        assert "MiniLM" in settings.embeddings_model_name

    def test_rag_thresholds_types(self):
        assert isinstance(settings.rag_green_max_slippage_days, int)
        assert isinstance(settings.rag_amber_max_slippage_days, int)
        assert isinstance(settings.rag_green_min_completion, float)
        assert isinstance(settings.rag_amber_min_completion, float)

    def test_rag_thresholds_ordering(self):
        """Green threshold must be tighter than Amber."""
        assert settings.rag_green_max_slippage_days < settings.rag_amber_max_slippage_days
        assert settings.rag_green_min_completion > settings.rag_amber_min_completion

    def test_prompt_templates_non_empty(self):
        assert settings.reasoning_prompt_template
        assert settings.data_extraction_prompt_template

    def test_reasoning_prompt_has_placeholders(self):
        tpl = settings.reasoning_prompt_template
        for key in ("{project_id}", "{rag_color}", "{max_delay_days}"):
            assert key in tpl, f"Missing placeholder {key} in reasoning_prompt_template"

    def test_excel_sheet_names(self):
        assert settings.excel_project_plan_sheet  # non-empty
        assert settings.excel_summary_sheet  # non-empty

    def test_no_key_error_on_fresh_instantiation(self):
        """Creating a fresh Settings instance must not raise KeyError."""
        try:
            fresh = Settings()
            assert fresh is not None
        except KeyError as exc:
            pytest.fail(f"Settings raised KeyError: {exc}")
