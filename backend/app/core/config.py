from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # ── App ───────────────────────────────────────────────────────────────────
    APP_NAME: str = "AI Job Copilot"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    APP_BASE_URL: str = Field(default="http://localhost:3000", env="APP_BASE_URL")

    # ── Security ──────────────────────────────────────────────────────────────
    JWT_SECRET: str = Field(default="change-me-dev-secret-min-32-chars!!", env="JWT_SECRET")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    ENCRYPTION_KEY: str | None = Field(default=None, env="ENCRYPTION_KEY")

    # ── PostgreSQL ────────────────────────────────────────────────────────────
    DATABASE_URL: str = Field(
        default="postgresql://copilot:copilot_dev@postgres:5432/jobcopilot",
        env="DATABASE_URL",
    )

    # ── Redis ─────────────────────────────────────────────────────────────────
    REDIS_URL: str = Field(default="redis://redis:6379", env="REDIS_URL")
    REDIS_APPROVAL_TTL_SECONDS: int = 172800  # 48 hours

    # ── Qdrant ────────────────────────────────────────────────────────────────
    QDRANT_URL: str = Field(default="http://qdrant:6333", env="QDRANT_URL")
    QDRANT_COLLECTION_JOBS: str = "jobs"
    QDRANT_COLLECTION_PROFILES: str = "profiles"

    # ── Neo4j ─────────────────────────────────────────────────────────────────
    NEO4J_URI: str = Field(default="bolt://neo4j:7687", env="NEO4J_URI")
    NEO4J_USER: str = Field(default="neo4j", env="NEO4J_USER")
    NEO4J_PASSWORD: str = Field(default="copilot_dev", env="NEO4J_PASSWORD")

    # ── LLM via LiteLLM ───────────────────────────────────────────────────────
    LLM_MODEL: str = Field(default="ollama/qwen2.5:14b", env="LLM_MODEL")
    LLM_MODEL_RESUME: str | None = Field(default=None, env="LLM_MODEL_RESUME")
    LLM_MODEL_COVER_LETTER: str | None = Field(default=None, env="LLM_MODEL_COVER_LETTER")
    LLM_MODEL_MATCHING: str | None = Field(default=None, env="LLM_MODEL_MATCHING")
    LLM_MODEL_INTERVIEW: str | None = Field(default=None, env="LLM_MODEL_INTERVIEW")

    # ── LLM API Keys ──────────────────────────────────────────────────────────
    OPENAI_API_KEY: str | None = Field(default=None, env="OPENAI_API_KEY")
    GEMINI_API_KEY: str | None = Field(default=None, env="GEMINI_API_KEY")
    ANTHROPIC_API_KEY: str | None = Field(default=None, env="ANTHROPIC_API_KEY")
    DEEPSEEK_API_KEY: str | None = Field(default=None, env="DEEPSEEK_API_KEY")
    GROQ_API_KEY: str | None = Field(default=None, env="GROQ_API_KEY")
    MINIMAX_API_KEY: str | None = Field(default=None, env="MINIMAX_API_KEY")
    COHERE_API_KEY: str | None = Field(default=None, env="COHERE_API_KEY")

    # ── Job matching ──────────────────────────────────────────────────────────
    MATCH_SCORE_THRESHOLD: int = 60
    MATCH_SCORE_AUTO_NOTIFY: int = 80

    # ── Email ─────────────────────────────────────────────────────────────────
    SMTP_HOST: str = Field(default="smtp.gmail.com", env="SMTP_HOST")
    SMTP_PORT: int = 587
    SMTP_USER: str | None = Field(default=None, env="SMTP_USER")
    SMTP_PASS: str | None = Field(default=None, env="SMTP_PASS")

    # ── WhatsApp ──────────────────────────────────────────────────────────────
    WHATSAPP_TOKEN: str | None = Field(default=None, env="WHATSAPP_TOKEN")
    WHATSAPP_PHONE_ID: str | None = Field(default=None, env="WHATSAPP_PHONE_ID")
    WHATSAPP_TO_NUMBER: str | None = Field(default=None, env="WHATSAPP_TO_NUMBER")

    # ── Telegram ──────────────────────────────────────────────────────────────
    TELEGRAM_BOT_TOKEN: str | None = Field(default=None, env="TELEGRAM_BOT_TOKEN")
    TELEGRAM_WEBHOOK_URL: str | None = Field(default=None, env="TELEGRAM_WEBHOOK_URL")


    # ── Redis stream key names ────────────────────────────────────────────────
    REDIS_STREAM_JOBS_DISCOVERED: str = "jobs:stream"
    REDIS_STREAM_JOBS_SCORED: str = "jobs:scored"
    REDIS_STREAM_JOBS_RANKED: str = "jobs:ranked"
    REDIS_QUEUE_APPROVAL: str = "approval:queue"


    # ── Scheduler ─────────────────────────────────────────────────────────────
    SCHEDULER_ENABLED: bool = Field(default=True, env="SCHEDULER_ENABLED")
    SCHEDULER_DISCOVERY_HOURS: int = Field(default=6, env="SCHEDULER_DISCOVERY_HOURS")
    SCHEDULER_SCORE_MINUTES: int = Field(default=60, env="SCHEDULER_SCORE_MINUTES")
    SCHEDULER_APPROVAL_TIMEOUT_MINUTES: int = Field(default=30, env="SCHEDULER_APPROVAL_TIMEOUT_MINUTES")
    SCHEDULER_FOLLOWUP_MINUTES: int = Field(default=120, env="SCHEDULER_FOLLOWUP_MINUTES")
    SCHEDULER_DISCOVERY_KEYWORDS: str = Field(default="Java,Spring Boot,Microservices,Agentic AI", env="SCHEDULER_DISCOVERY_KEYWORDS")
    SCHEDULER_DISCOVERY_LOCATION: str = Field(default="Bangalore", env="SCHEDULER_DISCOVERY_LOCATION")
    SCHEDULER_DISCOVERY_SOURCES: str = Field(default="naukri,linkedin,indeed,wellfound", env="SCHEDULER_DISCOVERY_SOURCES")
    SCHEDULER_MIN_SCORE_NOTIFY: int = Field(default=75, env="SCHEDULER_MIN_SCORE_NOTIFY")
    SCHEDULER_AUTO_DRAFT: bool = Field(default=False, env="SCHEDULER_AUTO_DRAFT")
    SCHEDULER_DAILY_APP_LIMIT: int = Field(default=5, env="SCHEDULER_DAILY_APP_LIMIT")

    # ── Pipeline step toggles ──────────────────────────────────────────────────
    PIPELINE_CUSTOMISE_RESUME: bool = Field(default=True,  env="PIPELINE_CUSTOMISE_RESUME")
    PIPELINE_COVER_LETTER:     bool = Field(default=True,  env="PIPELINE_COVER_LETTER")
    PIPELINE_RECRUITER_OUTREACH: bool = Field(default=False, env="PIPELINE_RECRUITER_OUTREACH")
    PIPELINE_DRAFT_EMAIL:      bool = Field(default=True,  env="PIPELINE_DRAFT_EMAIL")
    model_config = {"env_file": ".env", "case_sensitive": True, "extra": "ignore"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
# Patch: add missing Redis stream key constants to Settings at module level