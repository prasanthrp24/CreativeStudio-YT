"""Quota ledger and response cache, stored in the app database."""

import hashlib
import json
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, delete
from sqlalchemy.orm import Session, sessionmaker

from creatorstudio_core.db.engine import make_session_factory, write_session_factory
from creatorstudio_core.db.models import ProviderCache, ProviderUsage, utcnow
from creatorstudio_providers.errors import QuotaExceededError

Clock = Callable[[], datetime]

# YouTube's daily quota resets at midnight Pacific time.
PACIFIC = ZoneInfo("America/Los_Angeles")


class UsageLedger:
    """Counts quota units per provider and day, and refuses calls over the limit.

    Units are reserved *before* the call, in a write-locked transaction, so two
    processes cannot both spend the last units. A failed call keeps its units:
    providers usually charge for failed requests too.
    """

    def __init__(
        self, engine: Engine, *, timezone: ZoneInfo = PACIFIC, clock: Clock = utcnow
    ) -> None:
        self._read: sessionmaker[Session] = make_session_factory(engine)
        self._write: sessionmaker[Session] = write_session_factory(engine)
        self._timezone = timezone
        self._clock = clock

    def day(self) -> str:
        return self._clock().astimezone(self._timezone).date().isoformat()

    def used(self, provider: str) -> int:
        with self._read() as session:
            row = session.get(ProviderUsage, (provider, self.day()))
            return row.units if row else 0

    def reserve(self, provider: str, units: int, *, limit: int) -> int:
        """Spend ``units`` or raise QuotaExceededError. Returns units used today."""
        if units < 0:
            raise ValueError("units must be >= 0")
        day = self.day()
        with self._write() as session, session.begin():
            row = session.get(ProviderUsage, (provider, day))
            used = row.units if row else 0
            if used + units > limit:
                raise QuotaExceededError(
                    f"{provider}: {units} units needed, {limit - used} of {limit} left today "
                    f"({day}, resets at midnight {self._timezone.key})"
                )
            if row is None:
                session.add(ProviderUsage(provider=provider, day=day, units=units))
            else:
                row.units = used + units
            return used + units


def cache_key(provider: str, operation: str, params: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"provider": provider, "operation": operation, "params": params},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


class ResponseCache:
    """Key-value cache with expiry. Values must be JSON-serialisable."""

    def __init__(self, engine: Engine, *, clock: Clock = utcnow) -> None:
        self._sessions: sessionmaker[Session] = make_session_factory(engine)
        self._clock = clock

    def get(self, key: str) -> Any | None:
        with self._sessions() as session:
            row = session.get(ProviderCache, key)
            if row is None or row.expires_at <= self._clock():
                return None
            return row.response

    def put(self, key: str, provider: str, value: Any, *, ttl: timedelta) -> None:
        if ttl <= timedelta(0):
            return
        now = self._clock()
        with self._sessions() as session, session.begin():
            session.merge(
                ProviderCache(
                    key=key, provider=provider, response=value, created_at=now, expires_at=now + ttl
                )
            )

    def purge_expired(self) -> int:
        with self._sessions() as session, session.begin():
            result = session.execute(
                delete(ProviderCache).where(ProviderCache.expires_at <= self._clock())
            )
            return int(result.rowcount or 0)  # type: ignore[attr-defined]
