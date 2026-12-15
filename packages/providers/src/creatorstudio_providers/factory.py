"""Build providers from settings, enforcing the external-call gate.

A provider whose calls leave this machine is built only when
``CS_ALLOW_EXTERNAL_PROVIDERS=true``. YouTube always leaves the machine; a
text server counts as external unless its URL is loopback (127.0.0.1).
"""

from datetime import timedelta

import httpx
from sqlalchemy import Engine

from creatorstudio_core.config import Settings
from creatorstudio_providers.errors import ProviderDisabledError, ProviderNotConfiguredError
from creatorstudio_providers.openai_compat import OpenAICompatibleTextProvider, is_local_url
from creatorstudio_providers.store import ResponseCache, UsageLedger
from creatorstudio_providers.youtube import YouTubeResearchProvider

_GATE_HINT = "external providers are off; set CS_ALLOW_EXTERNAL_PROVIDERS=true in .env to allow"


def build_research_provider(
    settings: Settings, engine: Engine, *, client: httpx.Client | None = None
) -> YouTubeResearchProvider:
    if settings.youtube_api_key is None:
        raise ProviderNotConfiguredError("YouTube: set CS_YOUTUBE_API_KEY in .env")
    if not settings.allow_external_providers:
        raise ProviderDisabledError(f"YouTube: {_GATE_HINT}")
    return YouTubeResearchProvider(
        settings.youtube_api_key.get_secret_value(),
        ledger=UsageLedger(engine),
        cache=ResponseCache(engine),
        daily_quota=settings.youtube_daily_quota,
        cache_ttl=timedelta(hours=settings.research_cache_hours),
        client=client,
    )


def build_text_provider(
    settings: Settings, *, client: httpx.Client | None = None
) -> OpenAICompatibleTextProvider:
    if not is_local_url(settings.text_base_url) and not settings.allow_external_providers:
        raise ProviderDisabledError(f"Text ({settings.text_base_url}): {_GATE_HINT}")
    return OpenAICompatibleTextProvider(
        settings.text_base_url,
        model=settings.text_model,
        api_key=settings.text_api_key.get_secret_value() if settings.text_api_key else None,
        timeout_seconds=settings.text_timeout_seconds,
        max_retries=settings.text_max_retries,
        client=client,
    )


def research_availability(settings: Settings) -> tuple[str, str | None]:
    """("ready" | "not_configured" | "disabled", reason) without building anything."""
    if settings.youtube_api_key is None:
        return "not_configured", "YouTube: set CS_YOUTUBE_API_KEY in .env"
    if not settings.allow_external_providers:
        return "disabled", f"YouTube: {_GATE_HINT}"
    return "ready", None


def text_availability(settings: Settings) -> tuple[str, str | None]:
    """("local" | "external" | "disabled", reason). Says nothing about whether it is running."""
    if is_local_url(settings.text_base_url):
        return "local", None
    if not settings.allow_external_providers:
        return "disabled", f"Text ({settings.text_base_url}): {_GATE_HINT}"
    return "external", None
