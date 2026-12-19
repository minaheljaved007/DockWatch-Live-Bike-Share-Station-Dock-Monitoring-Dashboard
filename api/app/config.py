"""Strict API configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


REQUIRED_ENV_VARS = (
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "REDIS_HOST",
    "REDIS_PORT",
    "APP_VERSION",
    "APP_ENV",
)


@dataclass(frozen=True)
class ApiSettings:
    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str
    redis_host: str
    redis_port: int
    app_version: str
    app_env: str
    pushgateway_url: str


def _parse_int(name: str, raw: str) -> int:
    try:
        value = int(raw, 10)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer.") from exc
    if value < 1:
        raise ValueError(f"Environment variable {name} must be >= 1.")
    return value


def load_settings() -> ApiSettings:
    missing = [name for name in REQUIRED_ENV_VARS if not os.environ.get(name, "").strip()]
    if missing:
        raise ValueError(f"Missing required environment variable(s) for API: {', '.join(missing)}")

    return ApiSettings(
        postgres_host=os.environ["POSTGRES_HOST"].strip(),
        postgres_port=_parse_int("POSTGRES_PORT", os.environ["POSTGRES_PORT"].strip()),
        postgres_db=os.environ["POSTGRES_DB"].strip(),
        postgres_user=os.environ["POSTGRES_USER"].strip(),
        postgres_password=os.environ["POSTGRES_PASSWORD"],
        redis_host=os.environ["REDIS_HOST"].strip(),
        redis_port=_parse_int("REDIS_PORT", os.environ["REDIS_PORT"].strip()),
        app_version=os.environ["APP_VERSION"].strip(),
        app_env=os.environ["APP_ENV"].strip(),
        pushgateway_url=os.environ.get("PUSHGATEWAY_URL", "http://pushgateway:9091").strip(),
    )
