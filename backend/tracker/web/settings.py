"""Web-server settings, from environment variables (``TRACKER_WEB_*``).

Lists are given as JSON, e.g.
``TRACKER_WEB_CORS_ORIGINS='["https://app.example.com"]'``.
"""

from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MEBIBYTE = 1024 * 1024
_RATE_PATTERN = r"^\d{1,5}/(second|minute|hour|day)$"


class WebSettings(BaseSettings):
    """Limits and policies for web mode. Every value has a safe default."""

    model_config = SettingsConfigDict(env_prefix="TRACKER_WEB_", extra="ignore", frozen=True)

    cors_origins: list[str] = ["http://localhost:5173"]
    """Exact origins allowed to call the API and open WebSockets. Never ``*``."""

    max_sessions_per_client: Annotated[int, Field(ge=1, le=20)] = 2
    max_sessions: Annotated[int, Field(ge=1, le=100)] = 4
    """Global cap: each session runs a model on the CPU."""
    session_idle_timeout_s: Annotated[float, Field(ge=10, le=86_400)] = 300
    session_max_duration_s: Annotated[float, Field(ge=60, le=86_400)] = 3600
    reap_interval_s: Annotated[float, Field(gt=0, le=600)] = 15
    stats_interval_s: Annotated[float, Field(ge=0.1, le=5)] = 0.5
    max_events_per_session: Annotated[int, Field(ge=100, le=1_000_000)] = 10_000

    jpeg_quality: Annotated[int, Field(ge=30, le=95)] = 80
    browser_frame_max_bytes: Annotated[int, Field(ge=10_000, le=5 * MEBIBYTE)] = MEBIBYTE

    upload_dir: Path = Path(".data/uploads")
    """Outside any web root; a named volume in Docker."""
    upload_max_bytes: Annotated[int, Field(ge=MEBIBYTE, le=2048 * MEBIBYTE)] = 200 * MEBIBYTE
    upload_ttl_s: Annotated[float, Field(ge=60, le=86_400)] = 1800
    """Uploads not used by a session within this time are deleted."""

    allow_private_stream_hosts: bool = False
    """Allow rtsp/http sources on private or loopback addresses (SSRF risk)."""

    cache_url: Annotated[str, Field(pattern=r"^(memory|redis|rediss)://")] = "memory://"
    """``memory://`` (single instance) or ``redis://host:6379/0`` (shared)."""

    rate_limit_default: Annotated[str, Field(pattern=_RATE_PATTERN)] = "120/minute"
    rate_limit_sessions: Annotated[str, Field(pattern=_RATE_PATTERN)] = "10/minute"
    rate_limit_uploads: Annotated[str, Field(pattern=_RATE_PATTERN)] = "5/minute"

    docs_enabled: bool = True
    """Serve OpenAPI docs at /api/docs (turn off in production if not wanted)."""

    @field_validator("cors_origins")
    @classmethod
    def _check_origins(cls, value: list[str]) -> list[str]:
        for origin in value:
            parsed = urlparse(origin)
            if origin == "*" or parsed.scheme not in {"http", "https"} or not parsed.netloc:
                msg = f"CORS origin must be an explicit http(s) origin, got {origin!r}"
                raise ValueError(msg)
            if parsed.path not in {"", "/"} or parsed.query:
                msg = f"CORS origin must not contain a path, got {origin!r}"
                raise ValueError(msg)
        return [origin.rstrip("/") for origin in value]
