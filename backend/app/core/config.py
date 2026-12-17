from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WIFI_", extra="ignore")

    app_name: str = "Wi-Fi Zone Backend"
    database_url: str = "sqlite+aiosqlite:///./wifi_localizer.db"
    frontend_origins: tuple[str, ...] = (
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    )
    chrome_extension_origin: str | None = None
    # Built UI served by the API itself; None means the repository's frontend/dist.
    frontend_dist_dir: Path | None = None
    chrome_extension_origin_regex: str = r"^chrome-extension://[a-p]{32}$"
    stale_after_seconds: int = 120
    localization_window_seconds: int = 120
    auth_session_hours: int = 12
    auth_invite_hours: int = 72
    # Secure by default: the session cookie must not travel over plain HTTP.
    # Browsers accept Secure cookies on http://127.0.0.1 and http://localhost,
    # so local development keeps working. Serving the app over plain HTTP on
    # another host needs an explicit WIFI_AUTH_COOKIE_SECURE=false override.
    auth_cookie_secure: bool = True
    auth_cookie_name: str = "radar_session"
    # Active probing. Pinging a device both keeps its negotiated rate fresh and
    # yields latency, jitter and loss as independent localization features.
    probe_enabled: bool = True
    probe_interval_seconds: int = 20
    probe_count: int = 5
    probe_payload_bytes: int = 1400
    probe_timeout_ms: int = 1000
    probe_concurrency: int = 8
    # Reads this machine's own ARP cache so Radar sees the network without
    # waiting for a snapshot from the router UI extension.
    probe_discovery_enabled: bool = True
    # Working out which network the computer is on is separate from pinging: it
    # scopes everything Radar shows, so it keeps running when probing is off.
    network_detection_enabled: bool = True

    @field_validator(
        "probe_interval_seconds", "probe_count", "probe_timeout_ms", "probe_concurrency"
    )
    @classmethod
    def require_positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("probe settings must be positive")
        return value

    @field_validator("chrome_extension_origin")
    @classmethod
    def validate_extension_origin(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if not value.startswith("chrome-extension://"):
            raise ValueError("chrome_extension_origin must use chrome-extension://")
        return value.rstrip("/")

    @property
    def cors_origins(self) -> list[str]:
        origins = list(self.frontend_origins)
        if self.chrome_extension_origin:
            origins.append(self.chrome_extension_origin)
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
