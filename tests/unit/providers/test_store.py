from datetime import UTC, datetime, timedelta

import pytest
from conftest import FakeClock
from sqlalchemy import Engine

from creatorstudio_providers.errors import QuotaExceededError
from creatorstudio_providers.store import ResponseCache, UsageLedger, cache_key


def test_reserve_counts_and_refuses_over_limit(migrated_engine: Engine, clock: FakeClock) -> None:
    ledger = UsageLedger(migrated_engine, clock=clock)
    assert ledger.reserve("youtube", 100, limit=250) == 100
    assert ledger.reserve("youtube", 100, limit=250) == 200
    with pytest.raises(QuotaExceededError, match="50 of 250 left"):
        ledger.reserve("youtube", 100, limit=250)
    assert ledger.used("youtube") == 200  # refused call spent nothing
    assert ledger.used("other") == 0


def test_quota_day_resets_at_midnight_pacific(migrated_engine: Engine, clock: FakeClock) -> None:
    clock.now = datetime(2026, 3, 1, 7, 59, tzinfo=UTC)  # 23:59 Pacific (PST, UTC-8)
    ledger = UsageLedger(migrated_engine, clock=clock)
    ledger.reserve("youtube", 10, limit=10)
    assert ledger.day() == "2026-02-28"
    clock.advance(60)  # 00:00 Pacific
    assert ledger.day() == "2026-03-01"
    assert ledger.used("youtube") == 0
    ledger.reserve("youtube", 10, limit=10)


def test_negative_units_rejected(migrated_engine: Engine) -> None:
    with pytest.raises(ValueError):
        UsageLedger(migrated_engine).reserve("youtube", -1, limit=10)


def test_cache_round_trip_and_expiry(migrated_engine: Engine, clock: FakeClock) -> None:
    cache = ResponseCache(migrated_engine, clock=clock)
    key = cache_key("youtube", "search", {"q": "cats"})
    assert cache.get(key) is None
    cache.put(key, "youtube", {"items": [1]}, ttl=timedelta(hours=1))
    assert cache.get(key) == {"items": [1]}
    cache.put(key, "youtube", {"items": [2]}, ttl=timedelta(hours=1))  # overwrite
    assert cache.get(key) == {"items": [2]}
    clock.advance(3600)
    assert cache.get(key) is None
    assert cache.purge_expired() == 1


def test_zero_ttl_disables_cache(migrated_engine: Engine) -> None:
    cache = ResponseCache(migrated_engine)
    cache.put("k", "youtube", {"a": 1}, ttl=timedelta(0))
    assert cache.get("k") is None


def test_cache_key_is_order_independent() -> None:
    a = cache_key("youtube", "search", {"q": "x", "maxResults": 5})
    b = cache_key("youtube", "search", {"maxResults": 5, "q": "x"})
    assert a == b
    assert a != cache_key("youtube", "search", {"q": "y", "maxResults": 5})
