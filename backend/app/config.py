from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

_backend_dir = Path(__file__).resolve().parent.parent
_root_dir = _backend_dir.parent


class Settings(BaseSettings):
    database_url: str = "sqlite+aiosqlite:///./crm.db"
    redis_url: str = "redis://localhost:6379/0"
    woo_base_url: str = ""
    woo_consumer_key: str = ""
    woo_consumer_secret: str = ""
    woo_webhook_secret: str = ""
    woo_allow_insecure_http: bool = False
    jwt_secret_key: str = ""
    access_token_minutes: int = 60
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    resend_api_key: str = ""
    resend_test_mode: bool = True
    resend_test_recipient: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    email_from: str = "onboarding@resend.dev"
    cors_origins: str = "http://localhost:3000"

    model_config = SettingsConfigDict(
        env_file=(_backend_dir / ".env", _root_dir / ".env", ".env"),
        extra="ignore",
    )


settings = Settings()
