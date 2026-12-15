import threading

import pytest
from research_fakes import NOW, VIDEOS, FakeResearch, FakeText, factory, failing_factory

from creatorstudio_core.config import Settings
from creatorstudio_core.jobs.payloads import ResearchInsightsPayload, ResearchYouTubePayload
from creatorstudio_core.research import ResearchResult, build_video
from creatorstudio_core.research.models import InsightsResult
from creatorstudio_providers.errors import (
    ProviderDisabledError,
    ProviderRequestError,
    QuotaExceededError,
)
from creatorstudio_worker.handlers.base import JobCancelledError, JobContext, PermanentJobError
from creatorstudio_worker.handlers.research import (
    ResearchInsightsHandler,
    ResearchYouTubeHandler,
)

JOB = "00000000-0000-4000-8000-000000000001"


def ctx(settings: Settings) -> JobContext:
    return JobContext(job_id=JOB, project_id=None, settings=settings, shutdown=threading.Event())


def handler(research: object, text: object = None) -> ResearchYouTubeHandler:
    return ResearchYouTubeHandler(factory(research), factory(text or FakeText()), clock=lambda: NOW)


def test_research_fetches_ranks_and_summarises(settings: Settings) -> None:
    research, text = FakeResearch(), FakeText()
    payload = ResearchYouTubePayload(query=" compost ", published_within_days=30, region_code="GB")
    c = ctx(settings)
    result = ResearchResult.model_validate(handler(research, text).run(payload, c).data)
    assert [v.video_id for v in result.videos] == [v.video_id for v in VIDEOS]  # search order
    assert result.quota_units == 101
    assert result.insights is not None and len(result.insights.ideas) == 3
    assert result.insights_model == "fake-1.5b"
    assert result.insights_error is None
    assert c.progress == 1.0
    search = research.searches[0]
    assert search["query"] == "compost"
    assert search["region_code"] == "GB"
    assert search["published_after"].isoformat() == "2026-11-15T00:00:00+00:00"
    assert "compost" in text.calls[0][1].content


def test_insights_failure_keeps_research(settings: Settings) -> None:
    text = FakeText(ProviderRequestError("local-text: cannot connect (make text-server)"))
    data = handler(FakeResearch(), text).run(ResearchYouTubePayload(query="cats"), ctx(settings))
    result = ResearchResult.model_validate(data.data)
    assert len(result.videos) == 3
    assert result.insights is None
    assert "make text-server" in (result.insights_error or "")


def test_no_summary_when_not_requested_or_no_videos(settings: Settings) -> None:
    text = FakeText()
    handler(FakeResearch(), text).run(
        ResearchYouTubePayload(query="cats", summarize=False), ctx(settings)
    )
    handler(FakeResearch(videos=[]), text).run(ResearchYouTubePayload(query="cats"), ctx(settings))
    assert text.calls == []


@pytest.mark.parametrize(
    "error",
    [
        ProviderDisabledError("off"),
        QuotaExceededError("no units"),
        ProviderRequestError("bad key", status_code=400),
    ],
)
def test_unfixable_provider_errors_are_permanent(settings: Settings, error: Exception) -> None:
    with pytest.raises(PermanentJobError):
        handler(FakeResearch(error=error)).run(ResearchYouTubePayload(query="x1"), ctx(settings))


def test_server_errors_are_retried(settings: Settings) -> None:
    error = ProviderRequestError("YouTube: HTTP 503", status_code=503)
    with pytest.raises(ProviderRequestError):
        handler(FakeResearch(error=error)).run(ResearchYouTubePayload(query="x1"), ctx(settings))


def test_not_configured_at_build_time_is_permanent(settings: Settings) -> None:
    h = ResearchYouTubeHandler(failing_factory(ProviderDisabledError("off")), factory(FakeText()))
    with pytest.raises(PermanentJobError, match="off"):
        h.run(ResearchYouTubePayload(query="x1"), ctx(settings))


def test_cancel_before_start(settings: Settings) -> None:
    c = ctx(settings)
    c.mark_cancelled()
    with pytest.raises(JobCancelledError):
        handler(FakeResearch()).run(ResearchYouTubePayload(query="x1"), c)


def test_regenerate_insights(settings: Settings) -> None:
    text = FakeText('{"summary": "too short"}', FakeText().replies[0])
    payload = ResearchInsightsPayload(
        source_job_id=JOB, query="compost", videos=[build_video(v, NOW) for v in VIDEOS]
    )
    data = ResearchInsightsHandler(factory(text)).run(payload, ctx(settings)).data
    result = InsightsResult.model_validate(data)
    assert result.source_job_id == JOB
    assert len(text.calls) == 2  # first reply invalid, corrected on the second


def test_regenerate_fails_permanently_when_text_disabled(settings: Settings) -> None:
    payload = ResearchInsightsPayload(
        source_job_id=JOB, query="q", videos=[build_video(VIDEOS[0], NOW)]
    )
    h = ResearchInsightsHandler(failing_factory(ProviderDisabledError("text off")))
    with pytest.raises(PermanentJobError):
        h.run(payload, ctx(settings))


@pytest.mark.parametrize(
    "body",
    [
        {"query": "x"},
        {"query": "ok", "max_results": 51},
        {"query": "ok", "region_code": "gb"},
        {"query": "ok", "published_within_days": 0},
        {"query": "ok", "extra": 1},
    ],
)
def test_payload_validation(body: dict) -> None:
    with pytest.raises(ValueError):
        ResearchYouTubePayload.model_validate(body)
