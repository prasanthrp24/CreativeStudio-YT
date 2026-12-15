"""FastAPI application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from creatorstudio_api.middleware import RequestLoggingMiddleware
from creatorstudio_api.routes.health import router as health_router
from creatorstudio_api.routes.jobs import router as jobs_router
from creatorstudio_api.routes.projects import router as projects_router
from creatorstudio_api.routes.research import router as research_router
from creatorstudio_core import __version__
from creatorstudio_core.config import Settings, get_settings
from creatorstudio_core.db import migrate
from creatorstudio_core.db.engine import engine_from_settings, make_session_factory
from creatorstudio_core.jobs import JobQueue
from creatorstudio_core.structured_logging import configure_logging
from creatorstudio_core.workspace import ensure_workspace

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API. Pass ``settings`` to override the environment (e.g. in tests)."""
    settings = settings or get_settings()
    configure_logging("api", settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            ensure_workspace(settings.workspace_dir)
        except OSError:
            # Keep serving: /health will report the workspace as unavailable.
            logger.exception(
                "workspace_init_failed", extra={"workspace_dir": str(settings.workspace_dir)}
            )
        engine = engine_from_settings(settings)
        try:
            migrate.ensure_up_to_date(engine)
        except migrate.DatabaseNotReadyError as exc:
            logger.error("database_not_ready", extra={"detail": str(exc)})
            engine.dispose()
            raise
        app.state.engine = engine
        app.state.sessions = make_session_factory(engine)
        app.state.queue = JobQueue(
            engine,
            max_attempts=settings.job_max_attempts,
            retry_base_seconds=settings.job_retry_base_seconds,
        )
        logger.info(
            "api_started",
            extra={
                "environment": settings.environment,
                "version": __version__,
                "workspace_dir": str(settings.workspace_dir),
            },
        )
        yield
        engine.dispose()
        logger.info("api_stopped")

    app = FastAPI(
        title="CreatorStudio AI API",
        version=__version__,
        description="Local-first API for CreatorStudio AI.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.add_middleware(RequestLoggingMiddleware)
    app.include_router(health_router)
    app.include_router(projects_router)
    app.include_router(jobs_router)
    app.include_router(research_router)
    return app
