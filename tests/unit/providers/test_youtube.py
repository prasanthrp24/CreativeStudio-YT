import logging
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from conftest import FakeClock
from http_fakes import Recorder
from sqlalchemy import Engine

from creatorstudio_providers.errors import ProviderRequestError, QuotaExceededError
from creatorstudio_providers.store import ResponseCache, UsageLedger
from creatorstudio_providers.youtube import YouTubeResearchProvider, parse_duration

KEY = "AIza-test-secret-key"

SNIPPET = {
    "publishedAt": "2026-11-01T10:00:00Z",
    "channelId": "UC123",
    "channelTitle": "Tom &amp; Jerry Science",
    "title": "Why the sky&#39;s blue",
    "description": "Light scattering",
    "thumbnails": {
        "default": {"url": "https://i.ytimg.com/d.jpg"},
        "high": {"url": "https://i.ytimg.com/h.jpg"},
    },
}
SEARCH = {
    "items": [
        {"id": {"kind": "youtube#video", "videoId": "abcdefghijk"}, "snippet": SNIPPET},
        {"id": {"kind": "youtube#channel", "channelId": "UC9"}, "snippet": SNIPPET},
    ]
}
VIDEOS = {
    "items": [
        {
            "id": "abcdefghijk",
            "snippet": {**SNIPPET, "tags": ["science"], "categoryId": "27"},
            "contentDetails": {"duration": "PT1H2M3S"},
            "statistics": {"viewCount": "1500", "likeCount": "20"},
        }
    ]
}


def make(
    engine: Engine, clock: FakeClock, recorder: Recorder, *, quota: int = 10_000
) -> YouTubeResearchProvider:
    return YouTubeResearchProvider(
        KEY,
        ledger=UsageLedger(engine, clock=clock),
        cache=ResponseCache(engine, clock=clock),
        daily_quota=quota,
        cache_ttl=timedelta(hours=24),
        client=recorder.client(),
    )


def test_search_parses_unescapes_and_skips_non_videos(
    migrated_engine: Engine, clock: FakeClock
) -> None:
    rec = Recorder(httpx.Response(200, json=SEARCH))
    yt = make(migrated_engine, clock, rec)
    results = yt.search_videos("  sky colour ", max_results=5, region_code="gb")
    assert [r.video_id for r in results] == ["abcdefghijk"]
    assert results[0].title == "Why the sky's blue"
    assert results[0].channel_title == "Tom & Jerry Science"
    assert results[0].thumbnail_url == "https://i.ytimg.com/h.jpg"
    assert results[0].published_at == datetime(2026, 11, 1, 10, tzinfo=UTC)
    request = rec.requests[0]
    assert request.url.path == "/youtube/v3/search"
    assert request.url.params["q"] == "sky colour"
    assert request.url.params["regionCode"] == "GB"
    assert request.url.params["type"] == "video"
    assert yt.quota_used_today() == 100


def test_key_sent_in_header_never_in_url_or_logs(
    migrated_engine: Engine, clock: FakeClock, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    rec = Recorder(httpx.Response(200, json=SEARCH))
    yt = make(migrated_engine, clock, rec)
    yt.search_videos("x")
    request = rec.requests[0]
    assert request.headers["X-Goog-Api-Key"] == KEY
    assert KEY not in str(request.url)
    assert KEY not in caplog.text
    assert KEY not in repr(yt)


def test_repeat_search_is_cached_and_free(migrated_engine: Engine, clock: FakeClock) -> None:
    rec = Recorder(httpx.Response(200, json=SEARCH))
    yt = make(migrated_engine, clock, rec)
    first = yt.search_videos("cats")
    second = yt.search_videos("cats")
    assert first == second
    assert len(rec.requests) == 1
    assert yt.quota_used_today() == 100


def test_cache_expires(migrated_engine: Engine, clock: FakeClock) -> None:
    rec = Recorder(httpx.Response(200, json=SEARCH), httpx.Response(200, json=SEARCH))
    yt = make(migrated_engine, clock, rec)
    yt.search_videos("cats")
    clock.advance(24 * 3600 + 1)
    yt.search_videos("cats")
    assert len(rec.requests) == 2


def test_quota_refused_before_calling(migrated_engine: Engine, clock: FakeClock) -> None:
    rec = Recorder()  # any request would fail the test
    yt = make(migrated_engine, clock, rec, quota=99)
    with pytest.raises(QuotaExceededError):
        yt.search_videos("cats")
    assert rec.requests == []


def test_video_details(migrated_engine: Engine, clock: FakeClock) -> None:
    rec = Recorder(httpx.Response(200, json=VIDEOS))
    yt = make(migrated_engine, clock, rec)
    [video] = yt.video_details(["abcdefghijk", "abcdefghijk"])
    assert rec.requests[0].url.params["id"] == "abcdefghijk"  # de-duplicated
    assert video.duration_seconds == 3723
    assert video.view_count == 1500
    assert video.like_count == 20
    assert video.comment_count is None
    assert video.tags == ["science"]
    assert yt.quota_used_today() == 1


@pytest.mark.parametrize(
    "ids", [[], ["short"], ["abcdefghijk/../x"], [f"{i:011d}" for i in range(51)]]
)
def test_video_details_rejects_bad_ids(
    migrated_engine: Engine, clock: FakeClock, ids: list[str]
) -> None:
    yt = make(migrated_engine, clock, Recorder())
    with pytest.raises(ValueError):
        yt.video_details(ids)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"query": ""},
        {"query": "x" * 201},
        {"query": "x", "max_results": 0},
        {"query": "x", "max_results": 51},
        {"query": "x", "region_code": "GBR"},
        {"query": "x", "relevance_language": "english!"},
        {"query": "x", "published_after": datetime(2026, 1, 1)},  # naive
    ],
)
def test_search_validates_input(migrated_engine: Engine, clock: FakeClock, kwargs: dict) -> None:
    yt = make(migrated_engine, clock, Recorder())
    with pytest.raises(ValueError):
        yt.search_videos(**kwargs)


def test_quota_error_from_google(migrated_engine: Engine, clock: FakeClock) -> None:
    body = {"error": {"code": 403, "message": "quota", "errors": [{"reason": "quotaExceeded"}]}}
    yt = make(migrated_engine, clock, Recorder(httpx.Response(403, json=body)))
    with pytest.raises(QuotaExceededError):
        yt.search_videos("x")


def test_bad_key_error_is_readable_and_secret_free(
    migrated_engine: Engine, clock: FakeClock
) -> None:
    body = {
        "error": {
            "code": 400,
            "message": "API key not valid. Please pass a valid API key.",
            "errors": [{"reason": "badRequest"}],
        }
    }
    yt = make(migrated_engine, clock, Recorder(httpx.Response(400, json=body)))
    with pytest.raises(ProviderRequestError) as info:
        yt.search_videos("x")
    assert info.value.status_code == 400
    assert "API key not valid" in str(info.value)
    assert KEY not in str(info.value)


def test_network_error_and_unexpected_shape(migrated_engine: Engine, clock: FakeClock) -> None:
    rec = Recorder(
        httpx.ConnectError("boom"),
        httpx.Response(200, json={"items": [{"id": "abcdefghijk"}]}),  # no snippet
    )
    yt = make(migrated_engine, clock, rec)
    with pytest.raises(ProviderRequestError, match="network error"):
        yt.search_videos("x")
    with pytest.raises(ProviderRequestError, match="unexpected response"):
        yt.video_details(["abcdefghijk"])


def test_check_is_uncached_one_unit(migrated_engine: Engine, clock: FakeClock) -> None:
    rec = Recorder(httpx.Response(200, json={"items": []}), httpx.Response(200, json={"items": []}))
    yt = make(migrated_engine, clock, rec)
    yt.check()
    assert yt.check().startswith("ok, 2 of 10000")
    assert len(rec.requests) == 2


@pytest.mark.parametrize(
    ("value", "seconds"),
    [
        ("PT45S", 45),
        ("PT1M", 60),
        ("PT1H2M3S", 3723),
        ("P1DT1S", 86401),
        ("P0D", 0),
        ("", None),
        (None, None),
        ("PT", None),
        ("garbage", None),
    ],
)
def test_parse_duration(value: str | None, seconds: int | None) -> None:
    assert parse_duration(value) == seconds
