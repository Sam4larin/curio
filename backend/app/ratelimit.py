"""A small in-memory rate limiter (one server process).

Every expensive action (finding a discovery, asking the AI, creating a
new anonymous visitor) is limited per visitor, per network address and
globally, so one person cannot use up the free quotas of the outside
services Curio relies on.
"""

import math
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, "")))
    except ValueError:
        return default


def limits() -> dict[str, tuple[int, int]]:
    """name -> (allowed actions, window in seconds)."""

    per_hour = _env_int("CURIO_DISCOVERIES_PER_HOUR", 30)

    return {
        "new_visitor": (30, 3600),
        "discover_visitor": (per_hour, 3600),
        "discover_address": (per_hour * 2, 3600),
        "discover_global": (_env_int("CURIO_DISCOVERIES_GLOBAL_PER_HOUR", 600), 3600),
        "ai_visitor": (15, 3600),
        "ai_global": (_env_int("CURIO_AI_DAILY_LIMIT", 100), 86400),
    }


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def check(self, key: str, limit: int, window: int) -> int:
        """Record an action. Returns 0 if allowed, else seconds to wait."""

        now = time.monotonic()

        with self._lock:
            hits = self._hits[key]

            while hits and now - hits[0] >= window:
                hits.popleft()

            if len(hits) >= limit:
                return max(1, math.ceil(window - (now - hits[0])))

            hits.append(now)

            if len(self._hits) > 20000:
                self._prune(now, window)

            return 0

    def _prune(self, now: float, window: int) -> None:
        for key in [k for k, v in self._hits.items() if not v or now - v[-1] >= window]:
            del self._hits[key]


limiter = RateLimiter()


def enforce(name: str, subject: str, message: str) -> None:
    """Raise HTTP 429 when this subject has used up the named allowance."""

    limit, window = limits()[name]
    wait = limiter.check(f"{name}:{subject}", limit, window)

    if wait:
        minutes = max(1, math.ceil(wait / 60))

        raise HTTPException(
            status_code=429,
            detail=f"{message} Please try again in about {minutes} minute{'s' if minutes != 1 else ''}.",
            headers={"Retry-After": str(wait)},
        )
