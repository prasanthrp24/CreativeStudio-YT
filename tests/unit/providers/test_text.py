import json
import logging
from typing import Any

import httpx
import pytest
from http_fakes import Recorder
from pydantic import BaseModel, Field

from creatorstudio_providers.errors import ProviderRequestError, StructuredOutputError
from creatorstudio_providers.openai_compat import OpenAICompatibleTextProvider, is_local_url
from creatorstudio_providers.text import TextMessage, extract_json, generate_structured

USER = [TextMessage(role="user", content="secret project notes")]


def reply(text: str, **extra: Any) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "model": "qwen-local",
            "choices": [
                {"message": {"role": "assistant", "content": text}, "finish_reason": "stop"}
            ],
            "usage": {"prompt_tokens": 12, "completion_tokens": 4},
            **extra,
        },
    )


def make(rec: Recorder, **kwargs: Any) -> tuple[OpenAICompatibleTextProvider, list[float]]:
    sleeps: list[float] = []
    ticks = iter(range(1000))
    provider = OpenAICompatibleTextProvider(
        kwargs.pop("base_url", "http://127.0.0.1:8088/v1"),
        model="local",
        client=rec.client(),
        sleep=sleeps.append,
        monotonic=lambda: float(next(ticks)),
        **kwargs,
    )
    return provider, sleeps


def test_generate_sends_openai_request_and_logs_usage_not_content(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    rec = Recorder(reply("Hello there"))
    provider, _ = make(rec)
    result = provider.generate(USER, max_tokens=50, temperature=0.1)
    assert result.text == "Hello there"
    assert result.model == "qwen-local"
    assert (result.prompt_tokens, result.completion_tokens) == (12, 4)
    assert result.duration_seconds == 1.0
    assert result.tokens_per_second == 4.0
    request = rec.requests[0]
    assert request.url.path == "/v1/chat/completions"
    body = json.loads(request.content)
    assert body["messages"] == [{"role": "user", "content": "secret project notes"}]
    assert body["max_tokens"] == 50
    assert "response_format" not in body
    assert "Authorization" not in request.headers
    record = next(r for r in caplog.records if r.message == "text_generated")
    assert record.completion_tokens == 4  # type: ignore[attr-defined]
    assert "secret project notes" not in caplog.text
    assert "Hello there" not in caplog.text


def test_api_key_sent_as_bearer_and_hidden_from_repr() -> None:
    rec = Recorder(reply("ok"))
    provider, _ = make(rec, api_key="sk-test-123")
    provider.generate(USER)
    assert rec.requests[0].headers["Authorization"] == "Bearer sk-test-123"
    assert "sk-test-123" not in repr(provider)


def test_retries_connect_errors_and_503_then_succeeds() -> None:
    rec = Recorder(httpx.ConnectError("down"), httpx.Response(503), reply("ok"))
    provider, sleeps = make(rec, max_retries=2)
    assert provider.generate(USER).text == "ok"
    assert sleeps == [1.0, 2.0]


def test_gives_up_after_max_retries_with_hint() -> None:
    rec = Recorder(httpx.ConnectError("down"), httpx.ConnectError("down"))
    provider, _ = make(rec, max_retries=1)
    with pytest.raises(ProviderRequestError, match="make text-server"):
        provider.generate(USER)


def test_timeout_is_not_retried() -> None:
    rec = Recorder(httpx.ReadTimeout("slow"))
    provider, sleeps = make(rec, max_retries=2)
    with pytest.raises(ProviderRequestError, match="timed out"):
        provider.generate(USER)
    assert sleeps == []


def test_client_error_not_retried_and_reported() -> None:
    rec = Recorder(httpx.Response(400, json={"error": {"message": "context too long"}}))
    provider, sleeps = make(rec)
    with pytest.raises(ProviderRequestError, match="HTTP 400 context too long") as info:
        provider.generate(USER)
    assert info.value.status_code == 400
    assert sleeps == []


def test_unexpected_shape() -> None:
    provider, _ = make(Recorder(httpx.Response(200, json={"choices": []})))
    with pytest.raises(ProviderRequestError, match="unexpected response"):
        provider.generate(USER)


@pytest.mark.parametrize(
    "url", ["ftp://127.0.0.1/v1", "not a url", "http://user:pw@127.0.0.1:8088/v1"]
)
def test_rejects_bad_base_urls(url: str) -> None:
    with pytest.raises(ValueError):
        OpenAICompatibleTextProvider(url, model="m")


def test_is_local_url() -> None:
    assert is_local_url("http://127.0.0.1:8088/v1")
    assert is_local_url("http://localhost:11434/v1")
    assert is_local_url("http://[::1]:8088/v1")
    assert not is_local_url("https://api.example.com/v1")
    assert not is_local_url("http://127.0.0.1.example.com/v1")


def test_check_lists_models_and_generates() -> None:
    rec = Recorder(httpx.Response(200, json={"data": [{"id": "local"}]}), reply("ready"))
    provider, _ = make(rec)
    assert provider.check().startswith("ok, model qwen-local (1 served)")


class Idea(BaseModel):
    title: str = Field(min_length=3)
    hook: str


@pytest.mark.parametrize(
    "text",
    [
        '{"a": 1}',
        '```json\n{"a": 1}\n```',
        'Sure! Here it is: {"a": 1} Hope that helps.',
    ],
)
def test_extract_json(text: str) -> None:
    assert extract_json(text) == {"a": 1}


def test_extract_json_without_json() -> None:
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_structured_output_sends_schema_and_validates() -> None:
    rec = Recorder(reply('{"title": "Sky", "hook": "Why blue?"}'))
    provider, _ = make(rec)
    idea, results = generate_structured(provider, USER, Idea)
    assert idea == Idea(title="Sky", hook="Why blue?")
    assert len(results) == 1
    body = json.loads(rec.requests[0].content)
    assert body["response_format"]["json_schema"]["schema"]["title"] == "Idea"


def test_structured_output_retries_with_errors_then_succeeds() -> None:
    rec = Recorder(reply('{"title": "S"}'), reply('{"title": "Sky", "hook": "h"}'))
    provider, _ = make(rec)
    idea, results = generate_structured(provider, USER, Idea, attempts=2)
    assert idea.title == "Sky"
    assert len(results) == 2
    second = json.loads(rec.requests[1].content)["messages"]
    assert second[-2] == {"role": "assistant", "content": '{"title": "S"}'}
    assert "title" in second[-1]["content"] and "hook" in second[-1]["content"]


def test_structured_output_gives_up() -> None:
    rec = Recorder(reply("nope"), reply("still nope"))
    provider, _ = make(rec)
    with pytest.raises(StructuredOutputError, match="no valid Idea after 2 attempts"):
        generate_structured(provider, USER, Idea, attempts=2)
