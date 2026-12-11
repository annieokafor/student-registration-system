"""Rate limiting with the `limits` library: moving windows, counted per client IP (or per email address).

Counters live in RATE_LIMIT_STORAGE_URI. The default memory:// is per process: correct for one uvicorn
process, but reset on restart and not shared between workers (use redis://... for that).
"""
import math
import time
from collections.abc import Callable
from functools import cache

from fastapi import HTTPException, Request, status
from limits import RateLimitItem, parse_many, storage, strategies

from config import settings


@cache
def _limiter() -> strategies.MovingWindowRateLimiter:
    return strategies.MovingWindowRateLimiter(storage.storage_from_string(settings.rate_limit_storage_uri))


@cache
def _parse(spec: str) -> tuple[RateLimitItem, ...]:
    return tuple(parse_many(spec))


def reset() -> None:
    """Clear every counter (used by the tests)."""
    _limiter().storage.reset()


def client_ip(request: Request) -> str:
    # The direct peer. Behind a reverse proxy, run uvicorn with --proxy-headers --forwarded-allow-ips=<proxy>
    # so this is the real client; X-Forwarded-For is never trusted here, since any client can set it.
    return request.client.host if request.client else "unknown"


def hit(scope: str, key: str, spec: str) -> None:
    """Count one attempt for `key` in `scope`, or raise 429 with Retry-After if any window in `spec` is full."""
    limiter = _limiter()
    items = _parse(spec)
    for item in items:
        if not limiter.test(item, scope, key):
            reset_at = limiter.get_window_stats(item, scope, key).reset_time
            retry_after = max(1, math.ceil(reset_at - time.time()))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many requests. Try again in {retry_after} seconds.",
                headers={"Retry-After": str(retry_after)},
            )
    for item in items:
        limiter.hit(item, scope, key)


def limit_per_ip(scope: str, setting: str) -> Callable[[Request], None]:
    """A dependency that limits a route per client IP. The limit is read from settings on each request."""
    def check(request: Request) -> None:
        hit(scope, client_ip(request), getattr(settings, setting))
    return check
