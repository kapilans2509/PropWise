from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # env_ignore_empty: a blank line in .env (e.g. "DATABASE_URL=" copied from .env.example) means "use the default"
    model_config = SettingsConfigDict(env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"), extra="ignore",
                                      env_ignore_empty=True)

    app_env: str = "development"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'propwise.db').as_posix()}"
    jwt_secret: str = "dev-only-change-me"
    jwt_expiry_minutes: int = 720
    cors_origins: str = "http://localhost:5173"
    rate_limit_per_minute: int = 120

    # AI: if neither key is set, agents run in deterministic rules mode (labelled as such).
    llm_provider: str = "auto"  # auto | anthropic | gemini | rules
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    # Meta WhatsApp Cloud API. Missing token or phone number id => simulation mode.
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_api_version: str = "v21.0"

    # Google Calendar (optional). Missing => local calendar fallback.
    google_client_id: str = ""
    google_client_secret: str = ""
    google_refresh_token: str = ""
    google_calendar_id: str = "primary"

    upload_dir: str = str(BACKEND_DIR / "data" / "uploads")
    max_upload_mb: int = 15

    @property
    def whatsapp_live(self) -> bool:
        return bool(self.whatsapp_access_token and self.whatsapp_phone_number_id)

    @property
    def calendar_live(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret and self.google_refresh_token)

    @property
    def active_llm(self) -> str:
        if self.llm_provider != "auto":
            return self.llm_provider
        if self.anthropic_api_key:
            return "anthropic"
        if self.gemini_api_key:
            return "gemini"
        return "rules"


@lru_cache
def get_settings() -> Settings:
    return Settings()
