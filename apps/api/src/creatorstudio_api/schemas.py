"""Request and response models for the HTTP API."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from creatorstudio_core.research import ResearchInsights, ResearchResult

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# ISO 639 language code, optionally with a region: en, ta, en-GB
Language = Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")]


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    language: Language = "en"
    target_duration_seconds: int = Field(default=180, ge=10, le=3600)


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    language: str
    target_duration_seconds: int
    status: str
    created_at: datetime
    updated_at: datetime


class ProjectList(BaseModel):
    items: list[ProjectOut]
    limit: int
    offset: int


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    type: str
    project_id: str | None
    state: str
    progress: float = Field(description="0 to 1")
    attempts: int
    max_attempts: int
    cancel_requested: bool
    payload: dict[str, Any]
    result: dict[str, Any] | None
    error: str | None
    created_at: datetime
    run_after: datetime
    started_at: datetime | None
    finished_at: datetime | None
    updated_at: datetime


class ResearchStatus(BaseModel):
    youtube: Literal["ready", "not_configured", "disabled"]
    youtube_message: str | None
    quota_used_today: int
    quota_limit: int
    search_cost: int = Field(description="Units for one research run without cache")
    text: Literal["local", "external", "disabled"]
    text_message: str | None


class ResearchReportOut(BaseModel):
    """A research run (a research.youtube job) with its latest insights."""

    id: str = Field(description="The research job id")
    project_id: str | None
    state: str
    progress: float
    error: str | None
    request: dict[str, Any]
    created_at: datetime
    finished_at: datetime | None
    result: ResearchResult | None
    insights: ResearchInsights | None
    insights_model: str | None
    insights_error: str | None
    insights_job: JobOut | None = Field(description="Latest regeneration job, if any")


class ResearchReportList(BaseModel):
    items: list[ResearchReportOut]
