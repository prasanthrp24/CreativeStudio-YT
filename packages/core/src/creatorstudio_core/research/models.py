"""Research result contracts, shared by the worker (writes) and the API (reads)."""

from datetime import datetime

from pydantic import BaseModel, Field


class ResearchVideo(BaseModel):
    video_id: str
    url: str
    title: str
    channel_id: str
    channel_title: str
    published_at: datetime
    duration_seconds: int | None = None
    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    views_per_day: float | None = Field(default=None, description="Views / days since upload")
    engagement_rate: float | None = Field(
        default=None, description="(likes + comments) / views, when both are public"
    )
    thumbnail_url: str | None = None
    description: str = ""
    tags: list[str] = Field(default_factory=list)


class VideoIdea(BaseModel):
    title: str = Field(min_length=5, max_length=120)
    hook: str = Field(min_length=10, max_length=400)
    angle: str = Field(min_length=5, max_length=400)


class ResearchInsights(BaseModel):
    """What the text model must return (validated; invalid replies are rejected)."""

    summary: str = Field(min_length=20, max_length=1200)
    common_angles: list[str] = Field(min_length=2, max_length=6)
    gaps: list[str] = Field(min_length=1, max_length=5)
    ideas: list[VideoIdea] = Field(min_length=3, max_length=5)


class ResearchResult(BaseModel):
    """Stored as the research job's result."""

    query: str
    searched_at: datetime
    videos: list[ResearchVideo]
    quota_units: int = Field(description="YouTube units this run cost (0 when cached)")
    quota_used_today: int
    insights: ResearchInsights | None = None
    insights_model: str | None = None
    insights_error: str | None = None
    insights_seconds: float | None = None


class InsightsResult(BaseModel):
    """Stored as a research.insights job's result (regenerated insights)."""

    source_job_id: str
    insights: ResearchInsights
    insights_model: str
    insights_seconds: float
