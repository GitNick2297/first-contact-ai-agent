"""Per-IP rate limiting, in memory (the backend runs as exactly one instance).

Limits are sliding windows per (route, client). Every route has defaults that
can be overridden per env, e.g. RATE_LIMIT_NEW_SESSION="5/minute,30/day".
RATE_LIMIT_ENABLED=false switches everything off (local load tests).
RATE_LIMIT_TRUST_PROXY=true uses the X-Real-IP header set by Railway's proxy;
without it the header is ignored, so clients cannot fake their identity.
"""

from __future__ import annotations

import logging
import math
import os
import threading
import time
from collections import deque
from typing import Callable

from fastapi import HTTPException, Request

from app import texts

logger = logging.getLogger(__name__)

_UNITS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400}
_CLEANUP_EVERY = 1000

Rule = tuple[int, float]  # (max hits, window seconds)


def _flag(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def parse_rules(spec: str) -> list[Rule]:
    """'5/minute,30/day' → [(5, 60), (30, 86400)]. Invalid parts are skipped."""
    rules: list[Rule] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            count, unit = part.split("/", 1)
            rules.append((int(count), float(_UNITS[unit.strip().rstrip("s")])))
        except (ValueError, KeyError):
            logger.warning("Ignoring invalid rate limit rule %r", part)
    return rules


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._calls = 0

    def hit(self, key: str, rules: list[Rule]) -> float | None:
        """Record a request. Returns seconds to wait if a rule is exceeded, else None."""
        now = time.monotonic()
        longest = max(window for _, window in rules)
        with self._lock:
            self._calls += 1
            if self._calls % _CLEANUP_EVERY == 0:
                self._cleanup(now)
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= longest:
                hits.popleft()
            for limit, window in rules:
                recent = [t for t in hits if now - t < window]
                if len(recent) >= limit:
                    return max(1.0, window - (now - recent[0]))
            hits.append(now)
            return None

    def _cleanup(self, now: float) -> None:
        # Drop clients that have been quiet for a day (bounded memory).
        stale = [k for k, h in self._hits.items() if not h or now - h[-1] >= 86400]
        for k in stale:
            del self._hits[k]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def client_key(request: Request) -> str:
    if _flag("RATE_LIMIT_TRUST_PROXY", False):
        real_ip = (request.headers.get("x-real-ip") or "").strip()
        if real_ip:
            return real_ip
    return request.client.host if request.client else "unknown"


def rate_limit(name: str, default: str) -> Callable:
    """FastAPI dependency limiting one route, e.g. Depends(rate_limit("message", "20/minute"))."""
    env_name = f"RATE_LIMIT_{name.upper()}"

    async def dependency(request: Request) -> None:
        if not _flag("RATE_LIMIT_ENABLED", True):
            return
        rules = parse_rules(os.getenv(env_name) or default)
        if not rules:
            return
        retry_after = limiter.hit(f"{name}:{client_key(request)}", rules)
        if retry_after is not None:
            logger.warning("Rate limit hit on %s", name)
            raise HTTPException(
                status_code=429,
                detail=texts.ERR_RATE_LIMITED,
                headers={"Retry-After": str(math.ceil(retry_after))},
            )

    return dependency
