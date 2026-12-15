"""Job types and their payload contracts, shared by the API and the worker."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RENDER_SAMPLE = "render.sample"


class RenderSamplePayload(BaseModel):
    """Render a short test clip (FFmpeg test pattern + tone) to prove the pipeline."""

    model_config = ConfigDict(extra="forbid")

    preset: Literal["sample-720p"] = "sample-720p"
    duration_seconds: float = Field(default=5.0, ge=1.0, le=30.0)
