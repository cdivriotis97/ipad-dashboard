"""Configuration, read from environment variables only."""
import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Config:
    push_token: str
    password: str
    secret_key: str
    data_dir: str
    timezone: ZoneInfo
    latitude: float
    longitude: float
    weather_label: str
    stale_hours: float
    cookie_secure: bool


def _secret(env, name, minimum):
    value = env.get(name, "").strip()
    if len(value) < minimum:
        raise RuntimeError(f"{name} must be set to at least {minimum} characters")
    return value


def load(env=None):
    env = os.environ if env is None else env
    return Config(
        push_token=_secret(env, "PUSH_TOKEN", 32),
        password=_secret(env, "DASHBOARD_PASSWORD", 12),
        secret_key=_secret(env, "SECRET_KEY", 32),
        data_dir=env.get("DATA_DIR", "data"),
        timezone=ZoneInfo(env.get("TZ") or "Europe/Luxembourg"),
        latitude=float(env.get("WEATHER_LAT") or 49.61),
        longitude=float(env.get("WEATHER_LON") or 6.13),
        weather_label=env.get("WEATHER_LABEL") or "Luxembourg",
        stale_hours=float(env.get("STALE_HOURS") or 12),
        # Only turn this off to test over plain HTTP on your own machine.
        cookie_secure=env.get("COOKIE_SECURE", "true").lower() != "false",
    )
