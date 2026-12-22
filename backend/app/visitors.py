"""Anonymous visitors: one random cookie per browser, no personal data."""

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request, Response
from sqlalchemy import func, update
from sqlalchemy.orm import Session

from .database import get_db
from .discovery.daily import is_valid_timezone
from .models import Discovery, UserPreferences
from .ratelimit import enforce


COOKIE_NAME = "curio_visitor"
COOKIE_MAX_AGE = 60 * 60 * 24 * 365
TOUCH_INTERVAL = timedelta(hours=1)
DEFAULT_TIMEZONE = "UTC"


def hash_token(token: str) -> str:
    """Only this hash is stored, so a leaked database reveals no cookies."""

    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def client_address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _is_https(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "")

    return (
        request.url.scheme == "https"
        or forwarded.split(",")[0].strip().lower() == "https"
    )


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _adopt_enabled() -> bool:
    return os.getenv("CURIO_ADOPT_LEGACY", "1").strip().lower() not in {
        "0", "false", "no",
    }


def claim_legacy_profile(db: Session, token_hash: str) -> UserPreferences | None:
    """Give the first visitor the data from before visitors existed.

    A database created by the single-user version holds one profile
    without an owner. The first new visitor (normally its owner, on
    their own computer) takes it over. The claim is one atomic UPDATE so
    two simultaneous first visitors cannot both get it.
    """

    if not _adopt_enabled():
        return None

    candidate = (
        db.query(UserPreferences.id)
        .join(Discovery, Discovery.user_id == UserPreferences.id)
        .filter(UserPreferences.visitor_hash.is_(None))
        .order_by(UserPreferences.id)
        .first()
    )

    if candidate is None:
        return None

    result = db.execute(
        update(UserPreferences)
        .where(
            UserPreferences.id == candidate.id,
            UserPreferences.visitor_hash.is_(None),
        )
        .values(visitor_hash=token_hash, last_seen_at=func.now())
    )
    db.commit()

    if result.rowcount != 1:
        return None

    return db.get(UserPreferences, candidate.id)


def current_visitor(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> UserPreferences:
    """The visitor making this request, created on their first visit."""

    token = request.cookies.get(COOKIE_NAME, "")
    visitor = None

    if token and len(token) <= 128:
        visitor = (
            db.query(UserPreferences)
            .filter(UserPreferences.visitor_hash == hash_token(token))
            .first()
        )

    now = datetime.now(timezone.utc)

    if visitor is not None:
        if (
            visitor.last_seen_at is None
            or now - _aware(visitor.last_seen_at) > TOUCH_INTERVAL
        ):
            visitor.last_seen_at = now
            db.commit()

        return visitor

    enforce(
        "new_visitor",
        client_address(request),
        "Too many new visitors from this network.",
    )

    token = secrets.token_urlsafe(32)
    token_hash = hash_token(token)

    visitor = claim_legacy_profile(db, token_hash)

    if visitor is None:
        detected = request.headers.get("x-timezone", "").strip()

        visitor = UserPreferences(
            visitor_hash=token_hash,
            timezone=detected if is_valid_timezone(detected) else DEFAULT_TIMEZONE,
            last_seen_at=now,
        )
        db.add(visitor)
        db.commit()
        db.refresh(visitor)

    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=_is_https(request),
        path="/",
    )

    return visitor


def purge_inactive_visitors(db: Session, days: int | None = None) -> int:
    """Delete visitors (and all their data) not seen for a long time."""

    if days is None:
        try:
            days = int(os.getenv("CURIO_VISITOR_RETENTION_DAYS", "180"))
        except ValueError:
            days = 180

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    stale = (
        db.query(UserPreferences)
        .filter(
            UserPreferences.visitor_hash.is_not(None),
            func.coalesce(
                UserPreferences.last_seen_at,
                UserPreferences.created_at,
            ) < cutoff,
        )
        .limit(500)
        .all()
    )

    for visitor in stale:
        db.delete(visitor)

    db.commit()

    return len(stale)
