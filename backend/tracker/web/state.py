"""Application-wide readiness state (model loaded or not)."""

import asyncio
from collections.abc import Callable

from tracker.logging_setup import get_logger

logger = get_logger(__name__)


class Readiness:
    """Tracks the one-off model warm-up that gates ``/ready`` and session creation."""

    def __init__(self) -> None:
        self.model_loaded = False
        self.device = "unknown"
        self.error: str | None = None

    async def warm(self, warmup: Callable[[], str]) -> None:
        """Run ``warmup`` (blocking: downloads/loads models) in a worker thread."""
        try:
            self.device = await asyncio.to_thread(warmup)
        except Exception as exc:
            self.error = type(exc).__name__
            logger.exception("model_warmup_failed")
            return
        self.model_loaded = True
        logger.info("model_ready", device=self.device)
