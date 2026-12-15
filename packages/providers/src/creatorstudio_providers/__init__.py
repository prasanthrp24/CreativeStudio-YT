"""Interchangeable research and text providers (see docs/adr/0006-providers.md)."""

from creatorstudio_providers.errors import (
    ProviderDisabledError,
    ProviderError,
    ProviderNotConfiguredError,
    ProviderRequestError,
    QuotaExceededError,
    StructuredOutputError,
)
from creatorstudio_providers.factory import build_research_provider, build_text_provider
from creatorstudio_providers.research import ResearchProvider, VideoDetails, VideoSummary
from creatorstudio_providers.text import (
    TextMessage,
    TextProvider,
    TextResult,
    generate_structured,
)

__all__ = [
    "ProviderDisabledError",
    "ProviderError",
    "ProviderNotConfiguredError",
    "ProviderRequestError",
    "QuotaExceededError",
    "ResearchProvider",
    "StructuredOutputError",
    "TextMessage",
    "TextProvider",
    "TextResult",
    "VideoDetails",
    "VideoSummary",
    "build_research_provider",
    "build_text_provider",
    "generate_structured",
]
