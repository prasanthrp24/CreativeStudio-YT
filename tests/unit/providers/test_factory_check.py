from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import Engine

from creatorstudio_core.config import Settings
from creatorstudio_providers import __main__ as cli
from creatorstudio_providers.check import run_checks
from creatorstudio_providers.errors import ProviderDisabledError, ProviderNotConfiguredError
from creatorstudio_providers.factory import build_research_provider, build_text_provider


def test_defaults_are_safe(settings: Settings) -> None:
    assert settings.allow_external_providers is False
    assert settings.youtube_api_key is None
    assert settings.text_base_url.startswith("http://127.0.0.1")


def test_blank_key_from_env_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CS_YOUTUBE_API_KEY", "  ")
    assert Settings().youtube_api_key is None


def test_key_hidden_in_settings_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CS_YOUTUBE_API_KEY", "AIza-secret")
    settings = Settings()
    assert "AIza-secret" not in repr(settings)
    assert "AIza-secret" not in str(settings.model_dump())


def test_youtube_needs_key_then_permission(settings: Settings, migrated_engine: Engine) -> None:
    with pytest.raises(ProviderNotConfiguredError, match="CS_YOUTUBE_API_KEY"):
        build_research_provider(settings, migrated_engine)
    keyed = settings.model_copy(update={"youtube_api_key": SecretStr("k")})
    with pytest.raises(ProviderDisabledError, match="CS_ALLOW_EXTERNAL_PROVIDERS"):
        build_research_provider(keyed, migrated_engine)
    allowed = keyed.model_copy(update={"allow_external_providers": True})
    build_research_provider(allowed, migrated_engine).close()


def test_local_text_always_allowed_remote_gated(settings: Settings) -> None:
    provider = build_text_provider(settings)
    assert provider.is_local
    provider.close()
    remote = settings.model_copy(update={"text_base_url": "https://api.example.com/v1"})
    with pytest.raises(ProviderDisabledError):
        build_text_provider(remote)
    build_text_provider(remote.model_copy(update={"allow_external_providers": True})).close()


def test_check_reports_unconfigured_and_unreachable(
    settings: Settings, migrated_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(self: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", down)
    lines: list[str] = []
    local = settings.model_copy(update={"text_max_retries": 0})
    code = run_checks(local, migrated_engine, out=lines.append)
    assert code == 1
    assert "youtube  not configured" in lines[0]
    assert "text     FAILED" in lines[1]
    assert "make text-server" in lines[1]


def test_check_ok_when_nothing_enabled(settings: Settings, migrated_engine: Engine) -> None:
    lines: list[str] = []
    remote = settings.model_copy(update={"text_base_url": "https://api.example.com/v1"})
    assert run_checks(remote, migrated_engine, out=lines.append) == 0
    assert "disabled" in lines[1]


def test_cli_refuses_unmigrated_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CS_WORKSPACE_DIR", str(tmp_path / "ws"))
    assert cli.main(["check"]) == 1
    assert "upgrade" in capsys.readouterr().out
