from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, read from environment variables and the .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Flood Alert System"
    database_url: str = "postgresql+asyncpg://flood:flood@db:5432/flood"
    flood_api_url: str = "https://flood-api.open-meteo.com/v1/flood"
    weather_api_url: str = "https://api.open-meteo.com/v1/forecast"
    http_timeout_seconds: float = 20.0
    # Required for admin endpoints (GET /subscribers and managing /locations). Empty = admin access disabled.
    admin_token: str = ""
    # From @BotFather. SecretStr keeps it out of printed settings. Empty = Telegram disabled.
    telegram_bot_token: SecretStr = SecretStr("")
    # Automatic alert checks inside the API process. Tests turn the scheduler off.
    scheduler_enabled: bool = True
    alert_check_interval_hours: float = Field(6, gt=0)
    run_check_on_startup: bool = False
    # Browser origins allowed to call the API, comma separated: the dashboard dev server.
    cors_origins: str = "http://localhost:5173"


settings = Settings()
