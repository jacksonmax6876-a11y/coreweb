from pathlib import Path

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "sqlite:///./propulse.db"
    secret_key: str = "development-only-change-me"
    access_token_expire_minutes: int = 60
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    upload_dir: Path = Path(__file__).resolve().parent.parent / "uploads"
    private_receipt_dir: Path = Path(__file__).resolve().parent.parent / "private_receipts"
    supabase_url: str = ""
    supabase_service_role_key: SecretStr = SecretStr("")
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@corewebpropulse.ng"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def supabase_storage_enabled(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key.get_secret_value())

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value

    @model_validator(mode="after")
    def validate_supabase_settings(self):
        has_url = bool(self.supabase_url)
        has_key = bool(self.supabase_service_role_key.get_secret_value())
        if has_url != has_key:
            raise ValueError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set together")
        if has_url and not self.supabase_url.startswith("https://"):
            raise ValueError("SUPABASE_URL must use HTTPS")
        return self

settings = Settings()
