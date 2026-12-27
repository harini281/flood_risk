from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, read from environment variables and the .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Flood Intelligence"
    # The client's branding (see app/branding.py): shown in the dashboard, reports,
    # Telegram messages and emails. Colour is #RRGGBB; the logo an https:// URL or a path.
    brand_name: str = "Flood Intelligence"
    brand_logo_url: str = ""
    brand_primary_colour: str = "#1f8fb3"
    brand_contact: str = ""
    # "US": the public map, place search and automatic river setup cover the United States.
    # "WORLD": every showcase river and place.
    map_region: str = "US"
    # Place the region's well known rivers before a scheduled check, if they are not on the
    # map yet, so a new installation fills itself. Off in tests.
    auto_place_rivers: bool = True
    database_url: str = "postgresql+asyncpg://flood:flood@db:5432/flood"
    flood_api_url: str = "https://flood-api.open-meteo.com/v1/flood"
    weather_api_url: str = "https://api.open-meteo.com/v1/forecast"
    weather_archive_url: str = "https://archive-api.open-meteo.com/v1/archive"
    http_timeout_seconds: float = 20.0
    # Required for admin endpoints (GET /subscribers and managing /locations). Empty = admin access disabled.
    admin_token: str = ""
    # From @BotFather. SecretStr keeps it out of printed settings. Empty = Telegram disabled.
    telegram_bot_token: SecretStr = SecretStr("")
    # Automatic alert checks inside the API process. Tests turn the scheduler off.
    scheduler_enabled: bool = True
    # Each check also saves rain and river series and nearby cells for the dashboard.
    snapshot_extras_enabled: bool = True
    # Seconds between locations in a check, to stay inside Open-Meteo's free limits.
    score_spacing_seconds: float = 1.0
    alert_check_interval_hours: float = Field(6, gt=0)
    run_check_on_startup: bool = False
    # Browser origins allowed to call the API, comma separated: the dashboard dev server.
    cors_origins: str = "http://localhost:5173"
    # "production" turns on the startup checks in app/production.py, always-Secure cookies
    # and hides the API docs. Anything else is development.
    environment: str = "development"
    # The interactive API docs (/docs, /redoc, /openapi.json). Default: on in
    # development, off in production.
    api_docs: bool | None = None
    # Only for trying docker-compose.prod.yml on your own computer: lets DOMAIN=localhost
    # pass the production checks. Never set it on a real server.
    local_test: bool = False
    # Where the dashboard runs, for links in emails (verify address, reset password).
    dashboard_url: str = "http://localhost:5173"
    # The bot's @username, for t.me links that open it.
    telegram_bot_username: str = "nexor_flood_alert_bot"
    # "Log in with Telegram": the domain set with BotFather's /setdomain. Empty hides the
    # button and turns the endpoint off. The widget only works on that exact domain.
    telegram_login_domain: str = ""
    # OpenRouteService road routes for the trip planner (backend only). SecretStr keeps
    # the key out of printed settings. Empty = trips use an approximate straight line.
    ors_api_key: SecretStr = SecretStr("")
    # api.openrouteservice.org was retired on 2026-11-24 (HTTP 410); HeiGIT moved it here.
    ors_api_url: str = "https://api.heigit.org/openrouteservice"
    ors_timeout_seconds: float = Field(15, gt=0)
    # Open-Meteo place search.
    geocoding_api_url: str = "https://geocoding-api.open-meteo.com/v1/search"
    # Accounts: how long a sign-in lasts, and how long emailed links work.
    session_days: float = Field(7, gt=0)
    email_link_minutes: float = Field(30, gt=0)
    # Email. Empty smtp_host = development: links are written to the API log instead.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = ""
    smtp_starttls: bool = True

    @property
    def us_only(self) -> bool:
        return self.map_region.strip().upper() == "US"

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() == "production"

    @property
    def docs_enabled(self) -> bool:
        return (not self.is_production) if self.api_docs is None else self.api_docs

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
