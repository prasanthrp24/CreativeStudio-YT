"""Metrics for research videos and the prompt for the insights model."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from importlib import resources
from string import Template
from typing import Any

from creatorstudio_core.research.models import ResearchVideo

# The local model is slow (CS-006: about 6 tokens/s), so the prompt lists only the
# strongest videos, with titles and numbers but not descriptions.
INSIGHTS_VIDEO_LIMIT = 15
DESCRIPTION_LIMIT = 500
TAG_LIMIT = 15


def views_per_day(views: int | None, published_at: datetime, now: datetime) -> float | None:
    """Average daily views since upload. Videos younger than a day count as one day."""
    if views is None:
        return None
    days = max((now - published_at).total_seconds() / 86_400, 1.0)
    return round(views / days, 1)


def engagement_rate(views: int | None, likes: int | None, comments: int | None) -> float | None:
    if not views or likes is None:
        return None
    return round((likes + (comments or 0)) / views, 4)


def build_video(details: Any, now: datetime) -> ResearchVideo:
    """Build a ResearchVideo from a provider's video details (duck-typed)."""
    return ResearchVideo(
        video_id=details.video_id,
        url=f"https://www.youtube.com/watch?v={details.video_id}",
        title=details.title,
        channel_id=details.channel_id,
        channel_title=details.channel_title,
        published_at=details.published_at,
        duration_seconds=details.duration_seconds,
        view_count=details.view_count,
        like_count=details.like_count,
        comment_count=details.comment_count,
        views_per_day=views_per_day(details.view_count, details.published_at, now),
        engagement_rate=engagement_rate(
            details.view_count, details.like_count, details.comment_count
        ),
        thumbnail_url=details.thumbnail_url,
        description=details.description[:DESCRIPTION_LIMIT],
        tags=list(details.tags)[:TAG_LIMIT],
    )


def published_after_for(days: int | None, now: datetime) -> datetime | None:
    """Start of the UTC day ``days`` ago. Whole days keep the search cacheable."""
    if days is None:
        return None
    start = (now.astimezone(UTC) - timedelta(days=days)).date()
    return datetime(start.year, start.month, start.day, tzinfo=UTC)


def _duration(seconds: int | None) -> str:
    if seconds is None:
        return "?"
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def _number(value: float | None) -> str:
    if value is None:
        return "?"
    for limit, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if value >= limit:
            return f"{value / limit:.1f}{suffix}"
    return f"{value:.0f}"


def _clean(text: str) -> str:
    """One line, no prompt-breaking characters: titles are third-party text."""
    return " ".join(text.replace("<", "(").replace(">", ")").split())[:150]


def _template(name: str) -> Template:
    text = resources.files("creatorstudio_core.research").joinpath("prompts", name).read_text()
    return Template(text)


def insights_messages(
    query: str, videos: Sequence[ResearchVideo], *, language: str = "en"
) -> tuple[str, str]:
    """System and user prompts for the insights model.

    Lists the top videos by views per day. Prompt text lives in ``prompts/``.
    """
    ranked = sorted(videos, key=lambda v: v.views_per_day or 0, reverse=True)
    lines = [
        f"{i}. {_clean(v.title)} | channel: {_clean(v.channel_title)} | "
        f"{_number(v.view_count)} views | {_number(v.views_per_day)}/day | "
        f"{_duration(v.duration_seconds)} | {v.published_at.date().isoformat()}"
        for i, v in enumerate(ranked[:INSIGHTS_VIDEO_LIMIT], start=1)
    ]
    system = _template("insights.system.md").substitute(language=language)
    user = _template("insights.user.md").substitute(
        query=_clean(query), count=len(lines), videos="\n".join(lines)
    )
    return system.strip(), user.strip()
