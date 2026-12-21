from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SQLITE_PATH = (BACKEND_DIR / "travel_assistant.db").as_posix()


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    APP_NAME: str = "Intercity Travel Disruption Assistant"
    ENVIRONMENT: str = "development"
    DATABASE_URL: str = f"sqlite:///{DEFAULT_SQLITE_PATH}"

    JWT_SECRET_KEY: str = "dev-only-insecure-secret-change-in-production-min-32-chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REMEMBER_ME_EXPIRE_DAYS: int = 7

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    ADMIN_USERNAME: str = ""
    ADMIN_EMAIL: str = ""
    ADMIN_PASSWORD: str = ""

    ENABLE_WEB_SEARCH: bool = True
    TAVILY_API_KEY: str = ""
    SERPER_API_KEY: str = ""
    GOOGLE_CSE_API_KEY: str = ""
    GOOGLE_CSE_CX: str = ""

    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_FROM_NAME: str = "TravelAssist Support"
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    OTP_EXPIRE_MINUTES: int = 10
    OTP_MAX_ATTEMPTS: int = 5

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def resolved_database_url(self) -> str:
        prefix = "sqlite:///./"
        if self.DATABASE_URL.startswith(prefix):
            rel = self.DATABASE_URL[len(prefix):]
            return f"sqlite:///{(BACKEND_DIR / rel).as_posix()}"
        return self.DATABASE_URL

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


_ENV_FILE_PATH = BACKEND_DIR / ".env"
_SETTINGS_CACHE: tuple[int | None, Settings] | None = None


def _clear_settings_cache() -> None:
    global _SETTINGS_CACHE
    _SETTINGS_CACHE = None


def get_settings() -> Settings:
    """Return Settings, automatically refreshing if backend/.env changes on disk."""
    global _SETTINGS_CACHE
    try:
        mtime_ns: int | None = _ENV_FILE_PATH.stat().st_mtime_ns
    except OSError:
        mtime_ns = None

    if _SETTINGS_CACHE is None or _SETTINGS_CACHE[0] != mtime_ns:
        _SETTINGS_CACHE = (mtime_ns, Settings())
    return _SETTINGS_CACHE[1]


get_settings.cache_clear = _clear_settings_cache
