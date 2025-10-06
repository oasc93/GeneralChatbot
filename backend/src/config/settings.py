from functools import lru_cache
from typing import Literal
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings
import logging


class Settings(BaseSettings):
    """Application settings with environment variable support."""

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
    }

    # Application Configuration
    app_title: str = Field(default="AI Platform Demo", description="Application title")
    app_version: str = Field(default="0.1.0", description="Application version")
    debug: bool = Field(default=False, description="Debug mode")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO", description="Logging level"
    )

    # Database Configuration (simplified - using only DATABASE_URL)
    database_url: str = Field(..., description="Database connection URL")

    # AI Configuration
    gemini_api_key: str = Field(..., description="Google Gemini API key")
    gemini_model: str = Field(
        default="gemini-2.5-flash-lite", description="Gemini model name"
    )

    # Memory Management
    max_conversation_history: int = Field(
        default=50, description="Max messages to load for context"
    )
    max_conversation_tokens: int = Field(
        default=8000, description="Max tokens in conversation context"
    )
    recent_messages_priority: int = Field(
        default=20, description="Recent messages to prioritize"
    )

    # API Configuration
    api_v1_prefix: str = Field(default="/api/v1", description="API version 1 prefix")

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        if not v.startswith(("postgresql://", "postgresql+asyncpg://")):
            raise ValueError("DATABASE_URL must be a valid PostgreSQL URL")
        return v

    @field_validator("gemini_api_key")
    @classmethod
    def validate_gemini_api_key(cls, v: str) -> str:
        if not v or len(v) < 20:  # Basic validation
            raise ValueError("GEMINI_API_KEY must be set to a valid API key")
        return v


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance with validation and logging."""
    try:
        settings = Settings()

        # Configure logging based on settings
        logging.basicConfig(
            level=getattr(logging, settings.log_level),
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        )
        logger = logging.getLogger(__name__)

        # Log successful configuration (with security)
        db_info = (
            settings.database_url.split("@")[-1]
            if "@" in settings.database_url
            else "Local"
        )
        api_key_masked = f"{'*' * 10}...{settings.gemini_api_key[-4:]}"

        logger.info(f"✅ Configuration loaded successfully:")
        logger.info(f"   - App: {settings.app_title} v{settings.app_version}")
        logger.info(f"   - Database: {db_info}")
        logger.info(f"   - AI Model: {settings.gemini_model}")
        logger.info(f"   - Debug Mode: {settings.debug}")
        logger.info(f"   - API Key: {api_key_masked}")

        return settings

    except Exception as e:
        print(f"❌ Configuration validation failed: {e}")
        raise


# Global settings instance
settings = get_settings()
