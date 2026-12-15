"""YouTube topic research for a project (runs as background jobs)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import ValidationError
from sqlalchemy import select

from creatorstudio_api.deps import EngineDep, QueueDep, SessionDep, SettingsDep
from creatorstudio_api.routes.projects import get_project_or_404
from creatorstudio_api.schemas import (
    JobOut,
    ResearchReportList,
    ResearchReportOut,
    ResearchStatus,
)
from creatorstudio_core.db.models import Job, JobState
from creatorstudio_core.jobs.payloads import (
    RESEARCH_INSIGHTS,
    RESEARCH_YOUTUBE,
    ResearchInsightsPayload,
    ResearchYouTubePayload,
)
from creatorstudio_core.research import ResearchResult
from creatorstudio_core.research.models import InsightsResult
from creatorstudio_providers.factory import research_availability, text_availability
from creatorstudio_providers.store import UsageLedger
from creatorstudio_providers.youtube import PROVIDER, SEARCH_COST, VIDEOS_COST

router = APIRouter(tags=["research"])


@router.get("/research/status")
def research_status(settings: SettingsDep, engine: EngineDep) -> ResearchStatus:
    """Can research run, and how much YouTube quota is left today?"""
    youtube, youtube_message = research_availability(settings)
    text, text_message = text_availability(settings)
    return ResearchStatus(
        youtube=youtube,  # type: ignore[arg-type]
        youtube_message=youtube_message,
        quota_used_today=UsageLedger(engine).used(PROVIDER),
        quota_limit=settings.youtube_daily_quota,
        search_cost=SEARCH_COST + VIDEOS_COST,
        text=text,  # type: ignore[arg-type]
        text_message=text_message,
    )


@router.post(
    "/projects/{project_id}/research",
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        404: {"description": "Project not found"},
        409: {"description": "YouTube is not configured or external calls are off"},
    },
)
def start_research(
    project_id: uuid.UUID,
    body: ResearchYouTubePayload,
    session: SessionDep,
    queue: QueueDep,
    settings: SettingsDep,
    response: Response,
) -> JobOut:
    """Queue a research run. The same request while one is active returns that job."""
    project = get_project_or_404(session, project_id)
    availability, message = research_availability(settings)
    if availability != "ready":
        raise HTTPException(status.HTTP_409_CONFLICT, message)
    language = project.language.split("-")[0]
    # Prefer videos in the project's language unless the request says otherwise.
    payload = body.model_copy(
        update={
            "insights_language": language,
            "relevance_language": body.relevance_language or language,
        }
    )
    result = queue.enqueue(RESEARCH_YOUTUBE, payload.model_dump(), project_id=project.id)
    response.headers["Location"] = f"/jobs/{result.job.id}"
    return JobOut.model_validate(result.job)


@router.get("/projects/{project_id}/research")
def list_research(
    project_id: uuid.UUID,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ResearchReportList:
    """Research runs for a project, newest first, each with its latest insights."""
    project = get_project_or_404(session, project_id)
    runs = session.scalars(
        select(Job)
        .where(Job.project_id == project.id, Job.type == RESEARCH_YOUTUBE)
        .order_by(Job.created_at.desc(), Job.id)
        .limit(limit)
    ).all()
    regenerations = session.scalars(
        select(Job)
        .where(Job.project_id == project.id, Job.type == RESEARCH_INSIGHTS)
        .order_by(Job.created_at.desc(), Job.id)
    ).all()
    latest: dict[str, Job] = {}
    for job in regenerations:
        latest.setdefault(str(job.payload.get("source_job_id")), job)
    return ResearchReportList(items=[_report(run, latest.get(run.id)) for run in runs])


@router.post(
    "/research/{job_id}/insights",
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        404: {"description": "Research run not found"},
        409: {"description": "Run not finished, has no videos, or text AI is off"},
    },
)
def regenerate_insights(
    job_id: uuid.UUID,
    session: SessionDep,
    queue: QueueDep,
    settings: SettingsDep,
    response: Response,
) -> JobOut:
    """Ask the text model again for this run's insights. Uses no YouTube quota."""
    run = session.get(Job, str(job_id))
    if run is None or run.type != RESEARCH_YOUTUBE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Research run not found")
    result = _result(run)
    if result is None or not result.videos:
        raise HTTPException(status.HTTP_409_CONFLICT, "This run has no videos to analyse")
    availability, message = text_availability(settings)
    if availability == "disabled":
        raise HTTPException(status.HTTP_409_CONFLICT, message)
    payload = ResearchInsightsPayload(
        source_job_id=run.id,
        query=result.query,
        language=str(run.payload.get("insights_language", "en")),
        videos=result.videos,
    )
    queued = queue.enqueue(
        RESEARCH_INSIGHTS, payload.model_dump(mode="json"), project_id=run.project_id
    )
    response.headers["Location"] = f"/jobs/{queued.job.id}"
    return JobOut.model_validate(queued.job)


def _result(run: Job) -> ResearchResult | None:
    if run.state != JobState.SUCCEEDED or not run.result:
        return None
    try:
        return ResearchResult.model_validate(run.result)
    except ValidationError:
        return None


def _report(run: Job, regeneration: Job | None) -> ResearchReportOut:
    result = _result(run)
    insights = result.insights if result else None
    model = result.insights_model if result else None
    error = result.insights_error if result else None
    if regeneration is not None and regeneration.state == JobState.SUCCEEDED:
        try:
            newer = InsightsResult.model_validate(regeneration.result)
            insights, model, error = newer.insights, newer.insights_model, None
        except ValidationError:
            pass
    return ResearchReportOut(
        id=run.id,
        project_id=run.project_id,
        state=run.state,
        progress=run.progress,
        error=run.error,
        request=run.payload,
        created_at=run.created_at,
        finished_at=run.finished_at,
        result=result,
        insights=insights,
        insights_model=model,
        insights_error=error,
        insights_job=JobOut.model_validate(regeneration) if regeneration else None,
    )
