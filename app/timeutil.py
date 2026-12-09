"""The database stores naive UTC. The API speaks local time (APP_TIMEZONE)."""
import calendar
from datetime import date, datetime, timedelta, timezone

from . import config


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_utc(local: datetime) -> datetime:
    if local.tzinfo is None:
        local = local.replace(tzinfo=config.TIMEZONE)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def to_local(utc: datetime) -> datetime:
    return utc.replace(tzinfo=timezone.utc).astimezone(config.TIMEZONE).replace(tzinfo=None)


def today() -> date:
    return datetime.now(config.TIMEZONE).date()


def next_date(current: date, repeat: str, anchor_day: int | None = None) -> date:
    """Next occurrence of a repeating date. anchor_day stops 31 -> 28 from sticking."""
    if repeat == "daily":
        return current + timedelta(days=1)
    if repeat == "weekly":
        return current + timedelta(weeks=1)
    if repeat == "monthly":
        year, month = (current.year + 1, 1) if current.month == 12 else (current.year, current.month + 1)
        day = min(anchor_day or current.day, calendar.monthrange(year, month)[1])
        return date(year, month, day)
    raise ValueError(f"Unknown repeat value: {repeat}")
