"""Health endpoint used by the web UI, scripts/dev.sh, make status and operators."""

import logging
from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from creatorstudio_api.deps import EngineDep, SettingsDep
from creatorstudio_core import __version__
from creatorstudio_core.db import migrate
from creatorstudio_core.workspace import is_workspace_writable

logger = logging.getLogger(__name__)
DatabaseStatus = Literal["ok", "outdated", "unavailable"]

router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: Literal["api"] = "api"
    version: str
    environment: str
    workspace_writable: bool
    database: DatabaseStatus


def database_status(engine: Engine) -> DatabaseStatus:
    try:
        migrate.ensure_up_to_date(engine)
    except migrate.DatabaseNotReadyError:
        return "outdated"
    except SQLAlchemyError:
        logger.exception("database_unavailable")
        return "unavailable"
    return "ok"


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "Workspace or database unavailable"}},
)
def health(response: Response, settings: SettingsDep, engine: EngineDep) -> HealthResponse:
    """Report API status. Returns 503 when the workspace cannot be written or
    the database is unreachable or not migrated."""
    writable = is_workspace_writable(settings.workspace_dir)
    database = database_status(engine)
    healthy = writable and database == "ok"
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if healthy else "degraded",
        version=__version__,
        environment=settings.environment,
        workspace_writable=writable,
        database=database,
    )
