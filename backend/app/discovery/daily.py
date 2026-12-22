"""Daily discovery: one stored discovery per local calendar day."""

from collections.abc import Callable
from datetime import date, datetime, time, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from ..models import Discovery, UserPreferences
from .engine import DiscoveryUnavailable


DEFAULT_DAILY_TIME = time(7, 0)


def is_valid_timezone(name: str) -> bool:
    """Check that a timezone name is a real IANA zone."""

    if not isinstance(name, str) or not name.strip():
        return False

    try:
        ZoneInfo(name.strip())
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return False

    return True


def resolve_timezone(name: str | None) -> tzinfo:
    """Return the named timezone, or UTC if it cannot be loaded."""

    if name and is_valid_timezone(name):
        return ZoneInfo(name.strip())

    return timezone.utc


def local_now(
    preferences: UserPreferences,
    now: datetime | None = None,
) -> datetime:
    """The current moment in the user's own timezone."""

    zone = resolve_timezone(preferences.timezone)

    if now is None:
        return datetime.now(zone)

    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    return now.astimezone(zone)


def parse_daily_time(value: str | None) -> time:
    """Parse an HH:MM string, falling back to the default morning time."""

    try:
        hours, minutes = str(value).split(":")
        return time(int(hours), int(minutes))
    except (ValueError, TypeError):
        return DEFAULT_DAILY_TIME


def daily_is_due(
    preferences: UserPreferences,
    now_local: datetime,
) -> bool:
    """True once the chosen time has passed on a day with daily enabled."""

    if not preferences.daily_discovery_enabled:
        return False

    scheduled = parse_daily_time(preferences.daily_discovery_time)

    return now_local.time().replace(tzinfo=None) >= scheduled


def get_daily_discovery(
    db: Session,
    day: date,
    user_id: int | None = None,
) -> Discovery | None:
    """Find the daily discovery stored for a visitor on a calendar day."""

    return (
        db.query(Discovery)
        .filter(
            Discovery.user_id == user_id,
            Discovery.is_daily.is_(True),
            Discovery.scheduled_date == day,
        )
        .first()
    )


def ensure_daily_discovery(
    db: Session,
    generate: Callable[..., Discovery],
    preferences: UserPreferences,
    now: datetime | None = None,
    force: bool = False,
) -> Discovery | None:
    """Return today's daily discovery, creating it when it is due.

    A day can only ever hold one daily discovery: the database enforces
    this, and a concurrent attempt that loses the race returns the
    discovery the winner stored. When the time has not yet arrived and
    ``force`` is false, nothing is created and None is returned.
    """

    now_local = local_now(preferences, now)
    today = now_local.date()
    user_id = preferences.id

    existing = get_daily_discovery(db, today, user_id)

    if existing is not None:
        return existing

    if not force and not daily_is_due(preferences, now_local):
        return None

    try:
        return generate(
            db,
            preferences=preferences,
            is_daily=True,
            scheduled_date=today,
        )

    except DiscoveryUnavailable:
        db.rollback()

        existing = get_daily_discovery(db, today, user_id)

        if existing is not None:
            return existing

        raise
