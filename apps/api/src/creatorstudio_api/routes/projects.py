"""Projects, and starting a render for a project."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import select

from creatorstudio_api.deps import QueueDep, SessionDep
from creatorstudio_api.schemas import JobOut, ProjectCreate, ProjectList, ProjectOut
from creatorstudio_core.db.models import Project, utcnow
from creatorstudio_core.jobs.payloads import RENDER_SAMPLE, RenderSamplePayload

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_project(body: ProjectCreate, session: SessionDep, response: Response) -> ProjectOut:
    now = utcnow()
    project = Project(**body.model_dump(), created_at=now, updated_at=now)
    with session.begin():
        session.add(project)
    response.headers["Location"] = f"/projects/{project.id}"
    return ProjectOut.model_validate(project)


@router.get("")
def list_projects(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ProjectList:
    projects = session.scalars(
        select(Project).order_by(Project.created_at.desc(), Project.id).limit(limit).offset(offset)
    ).all()
    return ProjectList(
        items=[ProjectOut.model_validate(p) for p in projects], limit=limit, offset=offset
    )


def get_project_or_404(session: SessionDep, project_id: uuid.UUID) -> Project:
    project = session.get(Project, str(project_id))
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    return project


@router.get("/{project_id}")
def get_project(project_id: uuid.UUID, session: SessionDep) -> ProjectOut:
    return ProjectOut.model_validate(get_project_or_404(session, project_id))


@router.post(
    "/{project_id}/render",
    status_code=status.HTTP_202_ACCEPTED,
    responses={404: {"description": "Project not found"}},
)
def start_render(
    project_id: uuid.UUID,
    body: RenderSamplePayload,
    session: SessionDep,
    queue: QueueDep,
    response: Response,
) -> JobOut:
    """Queue a render job. For now only the ``sample-720p`` test clip exists.

    Sending the same request again while that job is still queued or running
    returns the existing job instead of starting a second one.
    """
    project = get_project_or_404(session, project_id)
    result = queue.enqueue(RENDER_SAMPLE, body.model_dump(), project_id=project.id)
    response.headers["Location"] = f"/jobs/{result.job.id}"
    return JobOut.model_validate(result.job)
