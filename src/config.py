"""Application configuration via environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """App settings loaded from .env file."""

    # Anthropic
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-20250514"

    # ARES
    ares_base_url: str = (
        "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty"
    )
    ares_request_delay: float = 1.0

    # Database
    database_url: str = "postgresql+asyncpg://scanner:scanner@localhost:5432/praut_scanner"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Output
    output_dir: str = "./output"
    temp_dir: str = "./tmp"

    # App
    app_env: str = "development"
    log_level: str = "DEBUG"
    max_concurrent_scans: int = 5

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
