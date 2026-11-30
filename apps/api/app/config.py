from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_ADMIN_PLACEHOLDERS = {
    "",
    "changeme",
    "replace-me",
    "your-admin-token",
    "dev-local-admin-token",
    "admin",
    "secret",
    "password",
    "token",
    "test",
}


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
    stratafence_allow_public_live_ai: bool = False

    stratafence_env: str = "development"
    stratafence_database_url: str = "sqlite:///./data/stratafence.db"
    stratafence_cors_origins: str = "http://localhost:3000,http://localhost:3001"
    stratafence_enable_admin_endpoints: bool = False
    stratafence_admin_token: str = ""
    stratafence_max_recovery_attempts: int = 3
    stratafence_max_run_duration_seconds: int = 120
    stratafence_run_rate_limit_per_minute: int = 30

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.stratafence_cors_origins.split(",") if o.strip()]

    @property
    def has_secure_admin_token(self) -> bool:
        tok = self.stratafence_admin_token.strip()
        if len(tok) < 24:
            return False
        return tok.lower() not in INSECURE_ADMIN_PLACEHOLDERS

    def validate_security_posture(self) -> None:
        """Fail closed at startup if production runs with admin endpoints enabled and weak/missing token."""
        if self.stratafence_env.lower() == "production" and self.stratafence_enable_admin_endpoints:
            if not self.has_secure_admin_token:
                raise RuntimeError(
                    "Refusing to start in production with administrative endpoints enabled and "
                    "missing, placeholder, or weak (<24 chars) STRATAFENCE_ADMIN_TOKEN."
                )


@lru_cache
def get_settings() -> Settings:
    return Settings()
