"""Job types and their payload contracts, shared by the API and the worker."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from creatorstudio_core.research.models import ResearchVideo

RENDER_SAMPLE = "render.sample"


class RenderSamplePayload(BaseModel):
    """Render a short test clip (FFmpeg test pattern + tone) to prove the pipeline."""

    model_config = ConfigDict(extra="forbid")

    preset: Literal["sample-720p"] = "sample-720p"
    duration_seconds: float = Field(default=5.0, ge=1.0, le=30.0)


RESEARCH_YOUTUBE = "research.youtube"
RESEARCH_INSIGHTS = "research.insights"

SearchOrder = Literal["relevance", "viewCount", "date", "rating"]


class ResearchYouTubePayload(BaseModel):
    """Search YouTube for a topic, read the videos' public numbers, and (optionally)
    ask the text model for insights. Costs about 101 YouTube quota units, or none
    when the same search ran in the last CS_RESEARCH_CACHE_HOURS."""

    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    max_results: int = Field(default=25, ge=5, le=50)
    order: SearchOrder = "relevance"
    published_within_days: int | None = Field(default=None, ge=1, le=3650)
    region_code: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] | None = None
    relevance_language: Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}$")] | None = None
    summarize: bool = True
    # Language of the insights; the API sets it from the project.
    insights_language: Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")] = "en"


class ResearchInsightsPayload(BaseModel):
    """Regenerate insights for an earlier research run (no YouTube quota)."""

    model_config = ConfigDict(extra="forbid")

    source_job_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f-]{36}$")]
    query: str = Field(min_length=1, max_length=200)
    language: Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")] = "en"
    videos: list[ResearchVideo] = Field(min_length=1, max_length=50)
