"""Key-value cache behind an interface (in-memory by default, Redis-ready).

Switching to Redis is a configuration change (``TRACKER_WEB_CACHE_URL``),
not a code change, so several API instances can share upload metadata.
"""

import asyncio
import time
from collections.abc import Callable
from typing import Any, Protocol


class Cache(Protocol):
    """Minimal async cache used by the web layer."""

    async def get(self, key: str) -> str | None:
        """Return the value or ``None`` if missing or expired."""
        ...

    async def set(self, key: str, value: str, ttl_seconds: float) -> None:
        """Store ``value`` for ``ttl_seconds``."""
        ...

    async def delete(self, key: str) -> bool:
        """Remove ``key``; return whether it existed."""
        ...

    async def close(self) -> None:
        """Release connections."""
        ...


class InMemoryCache:
    """Process-local cache with expiry. Fine for a single instance."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._data: dict[str, tuple[str, float]] = {}
        self._clock = clock
        self._lock = asyncio.Lock()

    async def get(self, key: str) -> str | None:
        """Return the value or ``None`` if missing or expired."""
        async with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            value, expires = entry
            if self._clock() >= expires:
                del self._data[key]
                return None
            return value

    async def set(self, key: str, value: str, ttl_seconds: float) -> None:
        """Store ``value`` for ``ttl_seconds``."""
        async with self._lock:
            self._data[key] = (value, self._clock() + ttl_seconds)

    async def delete(self, key: str) -> bool:
        """Remove ``key``; return whether it existed (and was not expired)."""
        async with self._lock:
            entry = self._data.pop(key, None)
            return entry is not None and self._clock() < entry[1]

    async def close(self) -> None:
        """Nothing to release."""


class RedisCache:
    """Redis-backed cache shared by every API instance."""

    def __init__(self, url: str) -> None:
        from redis import asyncio as redis_asyncio  # noqa: PLC0415 - only when configured

        self._client: Any = redis_asyncio.from_url(url, decode_responses=True)

    async def get(self, key: str) -> str | None:
        """Return the value or ``None``."""
        value = await self._client.get(key)
        return str(value) if value is not None else None

    async def set(self, key: str, value: str, ttl_seconds: float) -> None:
        """Store ``value`` with an expiry."""
        await self._client.set(key, value, px=max(1, round(ttl_seconds * 1000)))

    async def delete(self, key: str) -> bool:
        """Remove ``key``; return whether it existed."""
        return bool(await self._client.delete(key))

    async def close(self) -> None:
        """Close the connection pool."""
        await self._client.aclose()


def create_cache(url: str) -> Cache:
    """Create the cache for ``memory://`` or ``redis(s)://...`` URLs."""
    if url.startswith("memory://"):
        return InMemoryCache()
    return RedisCache(url)
