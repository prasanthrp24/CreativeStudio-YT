"""Fake providers for research tests (no network, no model)."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from creatorstudio_core.config import Settings
from creatorstudio_providers.errors import ProviderError
from creatorstudio_providers.research import VideoDetails, VideoSummary
from creatorstudio_providers.text import TextMessage, TextResult

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)


def details(video_id: str, views: int, days_old: float, **extra: Any) -> VideoDetails:
    from datetime import timedelta

    return VideoDetails(
        video_id=video_id,
        title=extra.pop("title", f"Video {video_id}"),
        channel_id="UC1",
        channel_title="Channel",
        published_at=NOW - timedelta(days=days_old),
        view_count=views,
        like_count=extra.pop("likes", views // 20),
        comment_count=extra.pop("comments", views // 100),
        duration_seconds=extra.pop("duration", 300),
        **extra,
    )


VIDEOS = [
    details("aaaaaaaaaaa", 1000, 10),
    details("bbbbbbbbbbb", 90_000, 30),
    details("ccccccccccc", 500, 0.2),
]

INSIGHTS = {
    "summary": "Short practical explainers with clear visuals do best on this topic.",
    "common_angles": ["step by step", "mistakes to avoid"],
    "gaps": ["small balconies"],
    "ideas": [
        {"title": f"Idea number {i}", "hook": "A hook that grabs you", "angle": "fresh angle"}
        for i in range(3)
    ],
}


class FakeResearch:
    def __init__(self, videos: list[VideoDetails] | None = None, error: Exception | None = None):
        self.videos = VIDEOS if videos is None else videos
        self.error = error
        self.units = 0
        self.searches: list[dict[str, Any]] = []

    def search_videos(self, query: str, **kwargs: Any) -> list[VideoSummary]:
        if self.error:
            raise self.error
        self.searches.append({"query": query, **kwargs})
        self.units += 100
        return [
            VideoSummary(**v.model_dump(include=set(VideoSummary.model_fields)))
            for v in self.videos
        ]

    def video_details(self, video_ids: list[str]) -> list[VideoDetails]:
        self.units += 1
        return list(reversed([v for v in self.videos if v.video_id in video_ids]))

    def quota_used_today(self) -> int:
        return self.units


class FakeText:
    name = "fake-text"

    def __init__(self, *replies: str | Exception) -> None:
        self.replies = list(replies) or [json.dumps(INSIGHTS)]
        self.calls: list[list[TextMessage]] = []

    def generate(self, messages: list[TextMessage], **kwargs: Any) -> TextResult:
        self.calls.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return TextResult(text=reply, model="fake-1.5b", duration_seconds=2.0, completion_tokens=10)


def factory(provider: Any):
    @contextmanager
    def build(_settings: Settings) -> Iterator[Any]:
        yield provider

    return build


def failing_factory(error: ProviderError):
    @contextmanager
    def build(_settings: Settings) -> Iterator[Any]:
        raise error
        yield  # pragma: no cover

    return build
