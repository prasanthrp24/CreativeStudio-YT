"""Research jobs: YouTube topic search plus optional AI insights.

``research.youtube``  search (100 units) + video details (1 unit), then insights.
                      Insights are optional: if the text model is unavailable the
                      research still succeeds and the reason is saved.
``research.insights`` regenerate insights for an earlier run (no YouTube quota).
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import datetime
from typing import Any, ClassVar, Protocol

from creatorstudio_core.config import Settings
from creatorstudio_core.db.engine import engine_from_settings
from creatorstudio_core.db.models import utcnow
from creatorstudio_core.jobs.payloads import (
    RESEARCH_INSIGHTS,
    RESEARCH_YOUTUBE,
    ResearchInsightsPayload,
    ResearchYouTubePayload,
)
from creatorstudio_core.research import (
    ResearchInsights,
    ResearchResult,
    ResearchVideo,
    build_video,
    insights_messages,
    published_after_for,
)
from creatorstudio_core.research.models import InsightsResult
from creatorstudio_providers import (
    ProviderDisabledError,
    ProviderError,
    ProviderNotConfiguredError,
    ProviderRequestError,
    QuotaExceededError,
    TextMessage,
    TextProvider,
    build_research_provider,
    build_text_provider,
    generate_structured,
)
from creatorstudio_worker.handlers.base import HandlerResult, JobContext, PermanentJobError

logger = logging.getLogger(__name__)


class _Research(Protocol):
    def search_videos(self, query: str, **kwargs: Any) -> list[Any]: ...
    def video_details(self, video_ids: list[str]) -> list[Any]: ...
    def quota_used_today(self) -> int: ...


ResearchFactory = Callable[[Settings], AbstractContextManager[_Research]]
TextFactory = Callable[[Settings], AbstractContextManager[TextProvider]]
Clock = Callable[[], datetime]


@contextmanager
def default_research_provider(settings: Settings) -> Iterator[_Research]:
    engine = engine_from_settings(settings)  # for the quota ledger and cache
    try:
        provider = build_research_provider(settings, engine)
        try:
            yield provider
        finally:
            provider.close()
    finally:
        engine.dispose()


@contextmanager
def default_text_provider(settings: Settings) -> Iterator[TextProvider]:
    provider = build_text_provider(settings)
    try:
        yield provider
    finally:
        provider.close()


def _permanent_or_retry(exc: ProviderError) -> Exception:
    """Settings, quota and 4xx problems won't fix themselves; network/5xx might."""
    if isinstance(exc, ProviderNotConfiguredError | ProviderDisabledError | QuotaExceededError):
        return PermanentJobError(str(exc))
    if isinstance(exc, ProviderRequestError) and exc.status_code and exc.status_code < 500:
        return PermanentJobError(str(exc))
    return exc


def _generate_insights(
    text_factory: TextFactory,
    settings: Settings,
    query: str,
    videos: list[ResearchVideo],
    language: str,
) -> tuple[ResearchInsights, str, float]:
    system, user = insights_messages(query, videos, language=language)
    with text_factory(settings) as provider:
        insights, replies = generate_structured(
            provider,
            [TextMessage(role="system", content=system), TextMessage(role="user", content=user)],
            ResearchInsights,
            max_tokens=900,
            temperature=0.4,
            attempts=2,
        )
    seconds = round(sum(r.duration_seconds for r in replies), 1)
    return insights, replies[-1].model, seconds


class ResearchYouTubeHandler:
    job_type: ClassVar[str] = RESEARCH_YOUTUBE
    payload_model: ClassVar[type[ResearchYouTubePayload]] = ResearchYouTubePayload

    def __init__(
        self,
        research_factory: ResearchFactory = default_research_provider,
        text_factory: TextFactory = default_text_provider,
        clock: Clock = utcnow,
    ) -> None:
        self._research = research_factory
        self._text = text_factory
        self._clock = clock

    def run(self, payload: ResearchYouTubePayload, ctx: JobContext) -> HandlerResult:
        ctx.raise_if_stopping()
        now = self._clock()
        try:
            with self._research(ctx.settings) as provider:
                used_before = provider.quota_used_today()
                found = provider.search_videos(
                    payload.query,
                    max_results=payload.max_results,
                    order=payload.order,
                    published_after=published_after_for(payload.published_within_days, now),
                    region_code=payload.region_code,
                    relevance_language=payload.relevance_language,
                )
                ctx.report_progress(0.3)
                ctx.raise_if_stopping()
                ids = [v.video_id for v in found]
                details = provider.video_details(ids) if ids else []
                used_today = provider.quota_used_today()
        except ProviderError as exc:
            raise _permanent_or_retry(exc) from exc

        by_id = {d.video_id: d for d in details}
        videos = [build_video(by_id[i], now) for i in ids if i in by_id]  # search order
        result = ResearchResult(
            query=payload.query,
            searched_at=now,
            videos=videos,
            quota_units=used_today - used_before,
            quota_used_today=used_today,
        )
        ctx.report_progress(0.5)
        logger.info(
            "research_fetched",
            extra={"job_id": ctx.job_id, "videos": len(videos), "units": result.quota_units},
        )

        if payload.summarize and videos:
            ctx.raise_if_stopping()
            try:
                insights, model, seconds = _generate_insights(
                    self._text, ctx.settings, payload.query, videos, payload.insights_language
                )
                result.insights, result.insights_model = insights, model
                result.insights_seconds = seconds
            except ProviderError as exc:
                # Research data is still useful; save why insights are missing.
                result.insights_error = str(exc)
                logger.warning(
                    "research_insights_failed", extra={"job_id": ctx.job_id, "error": str(exc)}
                )
        ctx.report_progress(1.0)
        return HandlerResult(data=result.model_dump(mode="json"))


class ResearchInsightsHandler:
    job_type: ClassVar[str] = RESEARCH_INSIGHTS
    payload_model: ClassVar[type[ResearchInsightsPayload]] = ResearchInsightsPayload

    def __init__(self, text_factory: TextFactory = default_text_provider) -> None:
        self._text = text_factory

    def run(self, payload: ResearchInsightsPayload, ctx: JobContext) -> HandlerResult:
        ctx.raise_if_stopping()
        ctx.report_progress(0.1)
        try:
            insights, model, seconds = _generate_insights(
                self._text, ctx.settings, payload.query, payload.videos, payload.language
            )
        except ProviderError as exc:
            raise _permanent_or_retry(exc) from exc
        result = InsightsResult(
            source_job_id=payload.source_job_id,
            insights=insights,
            insights_model=model,
            insights_seconds=seconds,
        )
        return HandlerResult(data=result.model_dump(mode="json"))
