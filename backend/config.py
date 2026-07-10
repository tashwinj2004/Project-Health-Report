"""
Central configuration for the Zycus Project Health Reporting Agent.
All settings are loaded from environment variables via pydantic-settings.
Zero hardcoding — every threshold, model name, prompt, and path lives here.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ------------------------------------------------------------------ #
    # External services
    # ------------------------------------------------------------------ #
    groq_api_key: str = Field(..., alias="GROQ_API_KEY")
    groq_api_key_backup: str = Field("", alias="GROQ_API_KEY_BACKUP")
    mongodb_atlas_uri: str = Field(..., alias="MONGODB_ATLAS_URI")
    mongodb_db_name: str = Field("zycus_health", alias="MONGODB_DB_NAME")

    # ------------------------------------------------------------------ #
    # Paths
    # ------------------------------------------------------------------ #
    data_dir: str = Field("data", alias="DATA_DIR")
    faiss_index_path: str = Field("vector_store/faiss_index", alias="FAISS_INDEX_PATH")

    # ------------------------------------------------------------------ #
    # Server
    # ------------------------------------------------------------------ #
    app_host: str = Field("0.0.0.0", alias="APP_HOST")
    app_port: int = Field(8000, alias="APP_PORT")

    # ------------------------------------------------------------------ #
    # Scheduler
    # ------------------------------------------------------------------ #
    scheduler_interval_minutes: int = Field(60, alias="SCHEDULER_INTERVAL_MINUTES")

    # ------------------------------------------------------------------ #
    # JWT
    # ------------------------------------------------------------------ #
    jwt_secret_key: str = Field("change-me-in-production", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 30

    # ------------------------------------------------------------------ #
    # ML / Embeddings
    # ------------------------------------------------------------------ #
    groq_model_name: str = Field("llama-3.3-70b-versatile", alias="GROQ_MODEL_NAME")
    embeddings_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"

    # ------------------------------------------------------------------ #
    # Excel sheet names (swappable via env)
    # ------------------------------------------------------------------ #
    excel_project_plan_sheet: str = "Project Plan"
    excel_summary_sheet: str = "Summary"

    # ------------------------------------------------------------------ #
    # RAG thresholds
    # ------------------------------------------------------------------ #
    # Schedule slippage (days)
    rag_green_max_slippage_days: int = 5
    rag_amber_max_slippage_days: int = 14

    # Task completion rate (0.0–1.0)
    rag_green_min_completion: float = 0.90
    rag_amber_min_completion: float = 0.70

    # ------------------------------------------------------------------ #
    # Prompt templates (multiline strings, env-overridable)
    # ------------------------------------------------------------------ #
    reasoning_prompt_template: str = (
        "You are a senior programme manager writing an executive health report.\n"
        "Write ONLY the report below. Do NOT repeat the data section. Do NOT add 'DATA:' lines.\n\n"
        "## HEALTH SUMMARY\n"
        "[3 sentences: overall RAG={rag_color}, primary driver, stage {project_stage} at {completion_rate_pct}% vs {expected_rate_pct}% expected]\n\n"
        "## KEY FINDINGS & RECOMMENDATIONS\n"
        "* SCHEDULE: [{tasks_behind_schedule} tasks behind, max delay {max_delay_days} days, urgency level]\n"
        "* VELOCITY: [actual {completion_rate_pct}% vs expected {expected_rate_pct}%, deficit={velocity_deficit_pct}%]\n"
        "* RISK: [{at_risk_tasks} at-risk tasks, {tasks_on_hold} on hold, threat assessment]\n"
        "* ACTION: [specific steps for {manager_name} to address top blockers]\n"
        "* ESCALATION: [guidance for {rag_color} status — who acts, when, how]\n\n"
        "Project={project_id} | Manager={manager_name} | Stage={project_stage} | "
        "RAG={rag_color} | Completion={completion_rate_pct}% | Expected={expected_rate_pct}% | "
        "Velocity={velocity_deficit_pct}% | MaxDelay={max_delay_days}d | "
        "Behind={tasks_behind_schedule} | AtRisk={at_risk_tasks} | OnHold={tasks_on_hold} | "
        "Blockers={active_blockers} | Trajectory={timeline_trajectory} | "
        "Sentiment={sentiment_score}({sentiment_label})\n"
        "IMPORTANT: End your response after the ESCALATION bullet. Under 200 words."
    )

    data_extraction_prompt_template: str = (
        "Extract structured project task data from the provided Excel content.\n"
        "For each row identify: task name, baseline start/finish, actual start/finish,\n"
        "percent complete, and any blocker or comment text.\n"
        "Flag any unparseable values with #UNPARSEABLE."
    )


# Module-level singleton — import this everywhere
settings = Settings()
