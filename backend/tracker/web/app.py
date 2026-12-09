"""FastAPI application factory.

Run with ``uvicorn --factory tracker.web.app:create_app``. Everything the app
needs is created in the lifespan and stored on ``app.state``; tests pass
their own builder factory and warm-up so no model is ever downloaded.
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from tracker import __version__
from tracker.config import AppConfig, PipelineConfig, load_config
from tracker.core.detectors import DetectorFactory
from tracker.core.device import resolve_device
from tracker.core.interfaces import Warmable
from tracker.core.pipeline import PipelineBuilder
from tracker.core.trackers import TrackerFactory
from tracker.logging_setup import configure_logging, get_logger
from tracker.web.cache import create_cache
from tracker.web.errors import install_error_handlers
from tracker.web.middleware import (
    REQUEST_ID_HEADER,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from tracker.web.rate_limit import RateLimiter
from tracker.web.routes import API_PREFIX, build_router
from tracker.web.service import SessionService
from tracker.web.session_manager import BuilderFactory, SessionManager
from tracker.web.settings import WebSettings
from tracker.web.state import Readiness
from tracker.web.uploads import UploadStore
from tracker.web.ws import build_ws_router

logger = get_logger(__name__)


def default_warmup(config: AppConfig) -> Callable[[], str]:
    """Load (and download once) the detector and the tracker embedder."""

    def warmup() -> str:
        pipeline = config.pipeline
        device = resolve_device(pipeline.detector.device)
        detector = DetectorFactory.create(pipeline.detector, config.runtime.models_dir)
        if isinstance(detector, Warmable):
            detector.warmup()
        TrackerFactory.create(pipeline.tracker, device)
        return device

    return warmup


def default_builder_factory(config: AppConfig) -> BuilderFactory:
    """Each session gets its own model instances (they are not thread-safe)."""

    def factory(pipeline: PipelineConfig) -> PipelineBuilder:
        return PipelineBuilder.from_config(pipeline, config.runtime.models_dir)

    return factory


async def _reap_forever(service: SessionService, interval: float) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            await service.reap()
        except Exception:
            logger.exception("reaper_failed")


def create_app(
    *,
    app_config: AppConfig | None = None,
    web_settings: WebSettings | None = None,
    builder_factory: BuilderFactory | None = None,
    warmup: Callable[[], str] | None = None,
) -> FastAPI:
    """Build the API. Fails fast (at startup) if configuration is invalid."""
    config = app_config or load_config()
    configure_logging(config.runtime.log_level, json=config.runtime.log_json)
    settings = web_settings or WebSettings()
    readiness = Readiness()
    limiter = RateLimiter(settings.cache_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        cache = create_cache(settings.cache_url)
        uploads = UploadStore(
            settings.upload_dir,
            max_bytes=settings.upload_max_bytes,
            ttl_seconds=settings.upload_ttl_s,
            cache=cache,
        )
        service = SessionService(
            manager=SessionManager(settings),
            uploads=uploads,
            settings=settings,
            base_config=config.pipeline,
            builder_factory=builder_factory or default_builder_factory(config),
        )
        app.state.web_settings = settings
        app.state.readiness = readiness
        app.state.uploads = uploads
        app.state.service = service
        warm_task = asyncio.create_task(readiness.warm(warmup or default_warmup(config)))
        reaper = asyncio.create_task(_reap_forever(service, settings.reap_interval_s))
        logger.info("api_started", env=config.runtime.env, version=__version__)
        try:
            yield
        finally:
            reaper.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await reaper
            await service.shutdown()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await asyncio.wait_for(warm_task, timeout=1)
            await cache.close()
            logger.info("api_stopped")

    docs = settings.docs_enabled
    app = FastAPI(
        title="Object Detection & Tracking API",
        version=__version__,
        lifespan=lifespan,
        docs_url=f"{API_PREFIX.rsplit('/', 1)[0]}/docs" if docs else None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX.rsplit('/', 1)[0]}/openapi.json" if docs else None,
    )
    install_error_handlers(app)
    app.include_router(build_router(settings, limiter))
    app.include_router(build_ws_router(API_PREFIX))

    # Order: the last added middleware runs first (outermost).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER],
        allow_credentials=False,
        max_age=600,
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)
    return app
