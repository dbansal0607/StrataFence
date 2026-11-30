from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    stratafence_ai_mode: str = "offline"
    gemini_api_key: str = ""
    stratafence_gemini_model: str = "gemini-2.5-flash"
    stratafence_gemini_timeout_seconds: int = 20

    stratafence_env: str = "development"
    stratafence_database_url: str = "sqlite:///./data/stratafence.db"
    stratafence_cors_origins: str = "http://localhost:3000,http://localhost:3001"
    stratafence_admin_token: str = "dev-local-admin-token"
    stratafence_max_recovery_attempts: int = 3
    stratafence_max_run_duration_seconds: int = 120

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.stratafence_cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
