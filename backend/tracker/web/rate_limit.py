"""Per-client rate limiting as a FastAPI dependency.

Built on the ``limits`` library (moving window), with the same storage URL
as the cache: in memory for one instance, Redis to share limits across many.
"""

from collections.abc import Awaitable, Callable

from fastapi import Request
from limits import parse
from limits.aio.strategies import MovingWindowRateLimiter
from limits.storage import storage_from_string

from tracker.web.errors import ApiError


def client_key(request: Request) -> str:
    """Identify the caller by IP (set ``--proxy-headers`` behind a trusted proxy)."""
    return request.client.host if request.client else "unknown"


class RateLimiter:
    """Creates dependencies that enforce one limit per route and client."""

    def __init__(self, storage_url: str) -> None:
        url = "async+" + storage_url if not storage_url.startswith("async+") else storage_url
        self._limiter = MovingWindowRateLimiter(storage_from_string(url))

    def limit(self, rate: str, scope: str) -> Callable[[Request], Awaitable[None]]:
        """Return a dependency allowing ``rate`` (e.g. ``"10/minute"``) per client."""
        item = parse(rate)

        async def dependency(request: Request) -> None:
            if not await self._limiter.hit(item, scope, client_key(request)):
                raise ApiError(
                    429,
                    "rate_limited",
                    "Too many requests. Please wait a moment and try again.",
                    headers={"Retry-After": str(item.get_expiry())},
                )

        return dependency
