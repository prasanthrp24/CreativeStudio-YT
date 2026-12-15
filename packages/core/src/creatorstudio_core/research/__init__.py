"""YouTube topic research: result models, metrics and the insights prompt.

Pure business logic. It calls no provider and touches no database; the worker
fetches the data and runs the model (see docs/adr/0007-research.md).
"""

from creatorstudio_core.research.analysis import (
    INSIGHTS_VIDEO_LIMIT,
    build_video,
    insights_messages,
    published_after_for,
    views_per_day,
)
from creatorstudio_core.research.models import (
    ResearchInsights,
    ResearchResult,
    ResearchVideo,
    VideoIdea,
)

__all__ = [
    "INSIGHTS_VIDEO_LIMIT",
    "ResearchInsights",
    "ResearchResult",
    "ResearchVideo",
    "VideoIdea",
    "build_video",
    "insights_messages",
    "published_after_for",
    "views_per_day",
]
