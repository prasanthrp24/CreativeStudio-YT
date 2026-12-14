"""Health endpoint used by Compose, the web UI and operators."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel

from creatorstudio_core import __version__
from creatorstudio_core.config import Settings
from creatorstudio_core.workspace import is_workspace_writable

router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: Literal["api"] = "api"
    version: str
    environment: str
    workspace_writable: bool


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "Workspace unavailable"}},
)
def health(
    response: Response, settings: Annotated[Settings, Depends(get_app_settings)]
) -> HealthResponse:
    """Report API status. Returns 503 when the workspace cannot be written."""
    writable = is_workspace_writable(settings.workspace_dir)
    if not writable:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if writable else "degraded",
        version=__version__,
        environment=settings.environment,
        workspace_writable=writable,
    )
