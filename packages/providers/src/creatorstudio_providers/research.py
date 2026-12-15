"""Research provider interface: search public videos and read their metadata."""

from collections.abc import Sequence
from datetime import datetime
from typing import Literal, Protocol

from pydantic import BaseModel, Field

SearchOrder = Literal["relevance", "date", "viewCount", "rating"]


class VideoSummary(BaseModel):
    video_id: str
    title: str
    channel_id: str
    channel_title: str
    published_at: datetime
    description: str = ""
    thumbnail_url: str | None = None


class VideoDetails(VideoSummary):
    duration_seconds: int | None = None
    view_count: int | None = None
    like_count: int | None = None  # hidden by some channels
    comment_count: int | None = None  # None when comments are off
    tags: list[str] = Field(default_factory=list)
    category_id: str | None = None
    default_language: str | None = None


class ResearchProvider(Protocol):
    name: str

    def search_videos(
        self,
        query: str,
        *,
        max_results: int = 10,
        order: SearchOrder = "relevance",
        published_after: datetime | None = None,
        region_code: str | None = None,
        relevance_language: str | None = None,
    ) -> list[VideoSummary]: ...

    def video_details(self, video_ids: Sequence[str]) -> list[VideoDetails]: ...
