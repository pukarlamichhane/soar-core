from __future__ import annotations

import os
from dataclasses import dataclass


DEFAULT_ALLOWED_ORIGINS = ("http://localhost:5173",)


@dataclass(frozen=True)
class CoreSettings:
    internal_token: str
    allowed_origins: tuple[str, ...]
    host: str
    port: int
    allow_private_egress: bool
    max_response_bytes: int


def _read_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)

    if raw is None:
        return default

    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _read_int(name: str, default: int) -> int:
    raw = os.getenv(name)

    if raw is None or not raw.strip():
        return default

    try:
        return int(raw)
    except ValueError:
        return default


def _read_origins() -> tuple[str, ...]:
    raw = os.getenv("SOAR_CORE_ALLOWED_ORIGINS")

    if raw is None:
        return DEFAULT_ALLOWED_ORIGINS

    origins = tuple(
        origin.strip()
        for origin in raw.split(",")
        if origin.strip()
    )

    return origins or DEFAULT_ALLOWED_ORIGINS


def load_settings() -> CoreSettings:
    """Read settings on demand so tests and reloads observe env changes."""
    return CoreSettings(
        internal_token=os.getenv("SOAR_CORE_TOKEN", ""),
        allowed_origins=_read_origins(),
        host=os.getenv("SOAR_CORE_HOST", "127.0.0.1"),
        port=_read_int("SOAR_CORE_PORT", 8000),
        allow_private_egress=_read_bool("SOAR_EGRESS_ALLOW_PRIVATE", False),
        max_response_bytes=_read_int("SOAR_MAX_RESPONSE_BYTES", 5_000_000),
    )
