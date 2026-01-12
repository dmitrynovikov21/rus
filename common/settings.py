"""
Application settings using Pydantic for configuration management.
Loads configuration from environment variables.
"""

from functools import lru_cache
from typing import Optional, List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration settings loaded from environment variables."""

    # Telegram Bot Configuration
    bot_token: str = Field(..., env="BOT_TOKEN", description="Telegram Bot API Token")
    telegram_api_url: str = Field(
        default="https://api.telegram.org",
        description="Telegram Bot API URL (use local API for files >20MB)",
    )
    
    # Instagram API
    rocket_api_key: Optional[str] = Field(
        default=None,
        description="RocketAPI key for Instagram fallback"
    )

    # Telegram UserBot Configuration (For Scraper)
    tg_api_id: Optional[int] = Field(None, env="TG_API_ID")
    tg_api_hash: Optional[str] = Field(None, env="TG_API_HASH")
    tg_session_name: str = Field("tg_scraper", env="TG_SESSION_NAME")
    tg_session_strings: List[str] = Field(default_factory=list)

    @field_validator("tg_session_strings", mode="before")
    @classmethod
    def validate_session_strings(cls, v: str | List[str]) -> List[str]:
        """
        Parse TG_SESSIONS env var.
        Can be a JSON list ["session1", "session2"] or a comma-separated string.
        Also attempts to load numbered vars SESSION_1, SESSION_2, etc. if empty.
        """
        if isinstance(v, str):
            try:
                import json
                return json.loads(v)
            except json.JSONDecodeError:
                return [s.strip() for s in v.split(",") if s.strip()]
        elif isinstance(v, list):
            return v
        return []

    def load_extra_sessions(self):
        """Helper to load SESSION_1, SESSION_2... if main list is empty."""
        import os
        if not self.tg_session_strings:
            i = 1
            while True:
                s = os.getenv(f"SESSION_{i}")
                if s:
                    self.tg_session_strings.append(s)
                    i += 1
                else:
                    break

    # Database Configuration
    database_url: str = Field(
        ...,
        description="PostgreSQL connection URL (async driver)",
    )
    db_pool_size: int = Field(20, description="Database connection pool size")
    db_max_overflow: int = Field(10, description="Database max overflow connections")
    db_echo: bool = Field(False, description="Echo SQL queries (debug mode)")

    # Redis Configuration
    redis_url: str = Field(
        ...,
        description="Redis connection URL for task queue",
    )

    # Backend Core URL
    backend_core_url: str = Field(
        default="http://localhost:8080",
        env="BACKEND_CORE_URL",
        description="Backend Core API URL for user sync and ads",
    )

    # Webhook Configuration (for production)
    webhook_host: Optional[str] = Field(None, env="WEBHOOK_HOST", description="Public webhook host URL")
    webhook_path: str = Field("/webhook", env="WEBHOOK_PATH", description="Webhook path")
    webapp_host: str = Field("0.0.0.0", env="WEBAPP_HOST", description="Web app bind host")
    webapp_port: int = Field(8000, env="WEBAPP_PORT", description="Web app bind port")

    # Application Configuration
    debug: bool = Field(False, env="DEBUG", description="Enable debug mode")
    log_level: str = Field("INFO", env="LOG_LEVEL", description="Logging level")

    # Task Queue Configuration
    task_max_retries: int = Field(3, env="TASK_MAX_RETRIES", description="Maximum task retry attempts")
    task_timeout: int = Field(600, env="TASK_TIMEOUT", description="Task execution timeout (seconds)")

    # File Processing Configuration
    max_file_size_mb: int = Field(1950, env="MAX_FILE_SIZE_MB", description="Maximum file size in MB")
    temp_dir: str = Field("/tmp/bot_tasks", env="TEMP_DIR", description="Temporary files directory")

    @field_validator("database_url", mode="before")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        """Ensure database URL uses asyncpg driver."""
        if isinstance(v, str):
            if v.startswith("postgresql://"):
                v = v.replace("postgresql://", "postgresql+asyncpg://", 1)
            elif not v.startswith("postgresql+asyncpg://"):
                raise ValueError("Database URL must use asyncpg driver (postgresql+asyncpg://)")
        return v

    @field_validator("redis_url", mode="before")
    @classmethod
    def validate_redis_url(cls, v: str) -> str:
        """Ensure Redis URL is valid."""
        if isinstance(v, str) and not v.startswith("redis://"):
            raise ValueError("Redis URL must start with redis://")
        return v

    @property
    def webhook_url(self) -> Optional[str]:
        """Get full webhook URL."""
        if self.webhook_host:
            return f"{self.webhook_host}{self.webhook_path}"
        return None

    @property
    def max_file_size_bytes(self) -> int:
        """Get maximum file size in bytes."""
        return self.max_file_size_mb * 1024 * 1024

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"  # Allow extra env vars like TELEGRAM_API_ID


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached application settings.
    Uses LRU cache to avoid re-reading environment variables.
    
    Returns:
        Settings: Application configuration instance
    """
    return Settings()
