"""AmjChat - konfigurasi, dibaca dari environment atau file .env."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # wajib
    database_url: str
    jwt_secret: str

    # opsional
    gemini_api_key: str = ""
    audio_dir: str = "./storage/audio"
    engine_version: str = "fw-small-v1|gemini-flash|rubric-v1"

    # perilaku aplikasi
    access_token_hours: int = 24
    questions_per_exam: int = 5
    max_upload_mb: int = 25
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()  # type: ignore[call-arg]
