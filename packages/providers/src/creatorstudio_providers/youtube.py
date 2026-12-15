"""YouTube Data API v3 research provider (public metadata only).

* The API key is sent in the ``X-Goog-Api-Key`` header, never in the URL, so
  it cannot appear in logs, errors or proxies' access logs.
* Every call reserves its quota units first (search: 100, video details: 1)
  and is refused when the daily limit would be exceeded.
* Results are cached, so repeating a search costs nothing until it expires.
"""

import html
import logging
import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from creatorstudio_providers.errors import ProviderRequestError, QuotaExceededError
from creatorstudio_providers.research import SearchOrder, VideoDetails, VideoSummary
from creatorstudio_providers.store import ResponseCache, UsageLedger, cache_key

logger = logging.getLogger(__name__)

API_BASE_URL = "https://www.googleapis.com/youtube/v3"
PROVIDER = "youtube"
SEARCH_COST = 100
VIDEOS_COST = 1
MAX_IDS_PER_CALL = 50

_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_REGION = re.compile(r"^[A-Za-z]{2}$")
_LANGUAGE = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})?$")
_DURATION = re.compile(
    r"^P(?:(?P<w>\d+)W)?(?:(?P<d>\d+)D)?(?:T(?:(?P<h>\d+)H)?(?:(?P<m>\d+)M)?(?:(?P<s>\d+)S)?)?$"
)


def parse_duration(value: str | None) -> int | None:
    """ISO 8601 duration (``PT1H2M3S``) to seconds. None if missing or unknown."""
    if not value:
        return None
    match = _DURATION.match(value)
    if not match or value in {"P", "PT"}:
        return None
    parts = {k: int(v) for k, v in match.groupdict(default="0").items()}
    return (
        parts["w"] * 604_800 + parts["d"] * 86_400 + parts["h"] * 3_600 + parts["m"] * 60
    ) + parts["s"]


# Raw API shapes: only the fields used; anything else is ignored.
class _Raw(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class _Thumb(_Raw):
    url: str


class _Snippet(_Raw):
    published_at: datetime = Field(alias="publishedAt")
    channel_id: str = Field(alias="channelId")
    channel_title: str = Field(default="", alias="channelTitle")
    title: str
    description: str = ""
    thumbnails: dict[str, _Thumb] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)
    category_id: str | None = Field(default=None, alias="categoryId")
    default_language: str | None = Field(default=None, alias="defaultLanguage")


class _SearchId(_Raw):
    video_id: str | None = Field(default=None, alias="videoId")


class _SearchItem(_Raw):
    id: _SearchId
    snippet: _Snippet


class _Content(_Raw):
    duration: str | None = None


class _Stats(_Raw):
    view_count: int | None = Field(default=None, alias="viewCount")
    like_count: int | None = Field(default=None, alias="likeCount")
    comment_count: int | None = Field(default=None, alias="commentCount")


class _VideoItem(_Raw):
    id: str
    snippet: _Snippet
    content_details: _Content = Field(default_factory=_Content, alias="contentDetails")
    statistics: _Stats = Field(default_factory=_Stats)


class _ItemsPage[T](_Raw):
    items: list[T] = Field(default_factory=list)


def _thumbnail(snippet: _Snippet) -> str | None:
    for size in ("high", "medium", "default"):
        if size in snippet.thumbnails:
            return snippet.thumbnails[size].url
    return None


def _summary(video_id: str, s: _Snippet) -> dict[str, Any]:
    return {
        "video_id": video_id,
        "title": html.unescape(s.title),
        "channel_id": s.channel_id,
        "channel_title": html.unescape(s.channel_title),
        "published_at": s.published_at,
        "description": html.unescape(s.description),
        "thumbnail_url": _thumbnail(s),
    }


class YouTubeResearchProvider:
    name = PROVIDER

    def __init__(
        self,
        api_key: str,
        *,
        ledger: UsageLedger,
        cache: ResponseCache,
        daily_quota: int = 10_000,
        cache_ttl: timedelta = timedelta(hours=24),
        client: httpx.Client | None = None,
        base_url: str = API_BASE_URL,
    ) -> None:
        if not api_key:
            raise ValueError("api_key is required")
        self._api_key = api_key
        self._ledger = ledger
        self._cache = cache
        self._daily_quota = daily_quota
        self._cache_ttl = cache_ttl
        self._client = client or httpx.Client(timeout=30.0)
        self._base_url = base_url.rstrip("/")

    def __repr__(self) -> str:  # never show the key
        return f"YouTubeResearchProvider(daily_quota={self._daily_quota})"

    def close(self) -> None:
        self._client.close()

    def quota_used_today(self) -> int:
        return self._ledger.used(PROVIDER)

    def search_videos(
        self,
        query: str,
        *,
        max_results: int = 10,
        order: SearchOrder = "relevance",
        published_after: datetime | None = None,
        region_code: str | None = None,
        relevance_language: str | None = None,
    ) -> list[VideoSummary]:
        query = query.strip()
        if not 1 <= len(query) <= 200:
            raise ValueError("query must be 1-200 characters")
        if not 1 <= max_results <= 50:
            raise ValueError("max_results must be 1-50")
        if order not in ("relevance", "date", "viewCount", "rating"):
            raise ValueError(f"unsupported order: {order}")
        params: dict[str, Any] = {
            "part": "snippet",
            "type": "video",
            "q": query,
            "maxResults": max_results,
            "order": order,
        }
        if published_after is not None:
            if published_after.tzinfo is None:
                raise ValueError("published_after must be timezone-aware")
            params["publishedAfter"] = (
                published_after.astimezone(UTC).isoformat().replace("+00:00", "Z")
            )
        if region_code is not None:
            if not _REGION.match(region_code):
                raise ValueError("region_code must be two letters")
            params["regionCode"] = region_code.upper()
        if relevance_language is not None:
            if not _LANGUAGE.match(relevance_language):
                raise ValueError("relevance_language must be a language code such as 'en'")
            params["relevanceLanguage"] = relevance_language

        raw = self._cached_get("search", params, SEARCH_COST)
        page = self._parse(_ItemsPage[_SearchItem], raw)
        return [
            VideoSummary.model_validate(_summary(item.id.video_id, item.snippet))
            for item in page.items
            if item.id.video_id
        ]

    def video_details(self, video_ids: Sequence[str]) -> list[VideoDetails]:
        ids = list(dict.fromkeys(video_ids))  # unique, order kept
        if not 1 <= len(ids) <= MAX_IDS_PER_CALL:
            raise ValueError(f"give 1-{MAX_IDS_PER_CALL} video ids")
        bad = [i for i in ids if not _VIDEO_ID.match(i)]
        if bad:
            raise ValueError(f"invalid video id(s): {bad[:3]}")
        params = {"part": "snippet,contentDetails,statistics", "id": ",".join(ids)}
        raw = self._cached_get("videos", params, VIDEOS_COST)
        page = self._parse(_ItemsPage[_VideoItem], raw)
        return [
            VideoDetails.model_validate(
                {
                    **_summary(item.id, item.snippet),
                    "duration_seconds": parse_duration(item.content_details.duration),
                    "view_count": item.statistics.view_count,
                    "like_count": item.statistics.like_count,
                    "comment_count": item.statistics.comment_count,
                    "tags": item.snippet.tags,
                    "category_id": item.snippet.category_id,
                    "default_language": item.snippet.default_language,
                }
            )
            for item in page.items
        ]

    def check(self) -> str:
        """One uncached 1-unit call that proves the key works."""
        self._get("videos", {"part": "id", "id": "jNQXAC9IVRw"}, VIDEOS_COST)
        return f"ok, {self.quota_used_today()} of {self._daily_quota} units used today"

    # -- internals ----------------------------------------------------------

    def _cached_get(self, resource: str, params: dict[str, Any], cost: int) -> Any:
        key = cache_key(PROVIDER, resource, params)
        cached = self._cache.get(key)
        if cached is not None:
            logger.info("provider_cache_hit", extra={"provider": PROVIDER, "resource": resource})
            return cached
        raw = self._get(resource, params, cost)
        self._cache.put(key, PROVIDER, raw, ttl=self._cache_ttl)
        return raw

    def _get(self, resource: str, params: dict[str, Any], cost: int) -> Any:
        used = self._ledger.reserve(PROVIDER, cost, limit=self._daily_quota)
        logger.info(
            "provider_call",
            extra={"provider": PROVIDER, "resource": resource, "units": cost, "used_today": used},
        )
        try:
            response = self._client.get(
                f"{self._base_url}/{resource}",
                params=params,
                headers={"X-Goog-Api-Key": self._api_key, "Accept": "application/json"},
            )
        except httpx.TimeoutException as exc:
            raise ProviderRequestError(f"YouTube {resource}: timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderRequestError(
                f"YouTube {resource}: network error ({type(exc).__name__})"
            ) from exc
        if response.status_code != 200:
            raise self._error(resource, response)
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderRequestError(f"YouTube {resource}: response is not JSON") from exc

    @staticmethod
    def _error(resource: str, response: httpx.Response) -> Exception:
        reason, message = "", ""
        try:
            error = response.json().get("error", {})
            message = str(error.get("message", ""))[:200]
            errors = error.get("errors") or [{}]
            reason = str(errors[0].get("reason", ""))
        except (ValueError, AttributeError):
            pass
        if reason in {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded"}:
            return QuotaExceededError(f"YouTube {resource}: {reason}")
        detail = f"{reason}: {message}" if reason else message or response.reason_phrase
        return ProviderRequestError(
            f"YouTube {resource}: HTTP {response.status_code} {detail}".strip(),
            status_code=response.status_code,
        )

    @staticmethod
    def _parse[M: BaseModel](model: type[M], raw: Any) -> M:
        try:
            return model.model_validate(raw)
        except ValidationError as exc:
            raise ProviderRequestError(
                f"YouTube: unexpected response ({exc.error_count()} problems)"
            ) from exc
