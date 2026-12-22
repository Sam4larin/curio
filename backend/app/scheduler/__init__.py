"""Background work: prepare daily discoveries and tidy old visitors."""

import asyncio
import logging
import os
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from sqlalchemy import func

from ..database import SessionLocal
from ..discovery.daily import (
    daily_is_due,
    ensure_daily_discovery,
    get_daily_discovery,
    local_now,
)
from ..models import Discovery, UserPreferences
from ..visitors import purge_inactive_visitors


logger = logging.getLogger("curio.scheduler")

CHECK_INTERVAL_SECONDS = 60
RETRY_DELAY_SECONDS = 15 * 60
PURGE_EVERY_TICKS = 60

# Only visitors seen recently get their discovery prepared ahead of time;
# everyone else gets theirs when they next open Curio.
ACTIVE_WITHIN_DAYS = 3
MAX_PER_TICK = 5


def scheduler_enabled() -> bool:
    """The scheduler can be switched off (tests, one-off scripts)."""

    value = os.getenv("CURIO_DISABLE_SCHEDULER", "").strip().lower()

    return value not in {"1", "true", "yes"}


def run_daily_check(
    generate: Callable[..., Discovery],
    session_factory=SessionLocal,
    now: datetime | None = None,
) -> dict[str, int]:
    """Prepare today's discovery for active visitors whose time has come.

    Returns counts of what happened: created, failed, waiting (not yet
    due), done (already has one) and off (daily switched off).
    """

    outcome: Counter = Counter()
    moment = now or datetime.now(timezone.utc)
    cutoff = moment - timedelta(days=ACTIVE_WITHIN_DAYS)

    with session_factory() as db:
        visitors = (
            db.query(UserPreferences)
            .filter(
                UserPreferences.visitor_hash.is_not(None),
                func.coalesce(
                    UserPreferences.last_seen_at,
                    UserPreferences.created_at,
                ) >= cutoff,
            )
            .all()
        )

        for visitor in visitors:
            if not visitor.daily_discovery_enabled:
                outcome["off"] += 1
                continue

            now_local = local_now(visitor, now)

            if get_daily_discovery(db, now_local.date(), visitor.id):
                outcome["done"] += 1
                continue

            if not daily_is_due(visitor, now_local):
                outcome["waiting"] += 1
                continue

            if outcome["created"] + outcome["failed"] >= MAX_PER_TICK:
                outcome["waiting"] += 1
                continue

            try:
                ensure_daily_discovery(db, generate, visitor, now)
                outcome["created"] += 1
            except Exception:
                db.rollback()
                logger.exception("Could not create a daily discovery.")
                outcome["failed"] += 1

    return dict(outcome)


def run_housekeeping(session_factory=SessionLocal) -> int:
    """Remove visitors that have not been seen for months."""

    with session_factory() as db:
        return purge_inactive_visitors(db)


async def scheduler_loop(generate: Callable[..., Discovery]) -> None:
    """Check once a minute; back off for a while after a failure."""

    tick = 0

    while True:
        delay = CHECK_INTERVAL_SECONDS

        try:
            outcome = await asyncio.to_thread(run_daily_check, generate)

            if outcome.get("failed"):
                delay = RETRY_DELAY_SECONDS

            if tick % PURGE_EVERY_TICKS == 0:
                await asyncio.to_thread(run_housekeeping)

        except Exception:
            logger.exception("Scheduler check crashed.")
            delay = RETRY_DELAY_SECONDS

        tick += 1

        await asyncio.sleep(delay)
