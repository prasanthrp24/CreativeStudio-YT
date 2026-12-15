"""``make providers-check``: one cheap call per configured provider.

YouTube costs 1 quota unit; the text check generates a few tokens. Exit code
is 0 when every provider is ok, disabled or not configured, and 1 if any
configured and enabled provider fails.
"""

from collections.abc import Callable

from sqlalchemy import Engine

from creatorstudio_core.config import Settings
from creatorstudio_providers.errors import (
    ProviderDisabledError,
    ProviderError,
    ProviderNotConfiguredError,
)
from creatorstudio_providers.factory import build_research_provider, build_text_provider


def run_checks(settings: Settings, engine: Engine, *, out: Callable[[str], None] = print) -> int:
    failures = 0
    checks = {
        "youtube": lambda: build_research_provider(settings, engine),
        "text": lambda: build_text_provider(settings),
    }
    for name, build in checks.items():
        try:
            provider = build()
        except ProviderNotConfiguredError as exc:
            out(f"  {name:8} not configured: {exc}")
            continue
        except ProviderDisabledError as exc:
            out(f"  {name:8} disabled: {exc}")
            continue
        try:
            out(f"  {name:8} {provider.check()}")
        except ProviderError as exc:
            failures += 1
            out(f"  {name:8} FAILED: {exc}")
        finally:
            provider.close()
    return 1 if failures else 0
