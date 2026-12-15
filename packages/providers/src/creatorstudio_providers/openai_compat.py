"""Text provider for any OpenAI-compatible chat API.

Works with llama.cpp's ``llama-server`` and Ollama on this machine, and with
hosted APIs that speak the same protocol. Prompts and replies are not logged;
only the model, token counts and timing are.
"""

import logging
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

import httpx

from creatorstudio_providers.errors import ProviderRequestError
from creatorstudio_providers.text import TextMessage, TextResult

logger = logging.getLogger(__name__)

# Worth retrying: rate limits and temporary server trouble.
_RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def is_local_url(url: str) -> bool:
    """True when the URL points at this machine (loopback only)."""
    return (urlsplit(url).hostname or "").lower() in _LOCAL_HOSTS


class OpenAICompatibleTextProvider:
    def __init__(
        self,
        base_url: str,
        *,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 300.0,
        max_retries: int = 2,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        parts = urlsplit(base_url)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError("text base URL must be http(s)://host[:port]/path")
        if parts.username or parts.password:
            raise ValueError("put credentials in CS_TEXT_API_KEY, not in the URL")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.name = "local-text" if is_local_url(base_url) else f"text@{parts.hostname}"
        self._api_key = api_key
        self._max_retries = max_retries
        self._client = client or httpx.Client(timeout=httpx.Timeout(timeout_seconds, connect=10.0))
        self._sleep = sleep
        self._monotonic = monotonic

    def __repr__(self) -> str:  # never show the key
        return f"OpenAICompatibleTextProvider({self.base_url!r}, model={self.model!r})"

    @property
    def is_local(self) -> bool:
        return is_local_url(self.base_url)

    def close(self) -> None:
        self._client.close()

    def generate(
        self,
        messages: list[TextMessage],
        *,
        max_tokens: int = 512,
        temperature: float = 0.7,
        json_schema: dict[str, Any] | None = None,
    ) -> TextResult:
        if not messages:
            raise ValueError("messages must not be empty")
        if not 1 <= max_tokens <= 32_768:
            raise ValueError("max_tokens must be 1-32768")
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [m.model_dump() for m in messages],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if json_schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "output", "schema": json_schema},
            }
        started = self._monotonic()
        data = self._post("/chat/completions", body)
        duration = self._monotonic() - started
        try:
            choice = data["choices"][0]
            text = choice["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderRequestError(f"{self.name}: unexpected response shape") from exc
        usage = data.get("usage") or {}
        result = TextResult(
            text=text,
            model=str(data.get("model") or self.model),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            duration_seconds=round(duration, 3),
            finish_reason=choice.get("finish_reason"),
        )
        logger.info(
            "text_generated",
            extra={
                "provider": self.name,
                "model": result.model,
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
                "duration_seconds": result.duration_seconds,
                "finish_reason": result.finish_reason,
            },
        )
        return result

    def list_models(self) -> list[str]:
        data = self._get("/models")
        try:
            return [str(m["id"]) for m in data.get("data", [])]
        except (KeyError, TypeError) as exc:
            raise ProviderRequestError(f"{self.name}: unexpected /models response") from exc

    def check(self) -> str:
        models = self.list_models()
        result = self.generate(
            [TextMessage(role="user", content="Reply with the single word: ready")],
            max_tokens=8,
            temperature=0,
        )
        speed = result.tokens_per_second
        rate = f", {speed:.1f} tok/s" if speed else ""
        return (
            f"ok, model {result.model} ({len(models)} served), {result.duration_seconds:.1f}s{rate}"
        )

    # -- internals ----------------------------------------------------------

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def _get(self, path: str) -> Any:
        return self._request("GET", path, None)

    def _post(self, path: str, body: dict[str, Any]) -> Any:
        return self._request("POST", path, body)

    def _request(self, method: str, path: str, body: dict[str, Any] | None) -> Any:
        url = self.base_url + path
        for attempt in range(self._max_retries + 1):
            last = attempt == self._max_retries
            try:
                response = self._client.request(method, url, json=body, headers=self._headers())
            except httpx.ConnectError as exc:
                # Nothing was processed: safe to retry.
                if last:
                    raise ProviderRequestError(
                        f"{self.name}: cannot connect to {self.base_url} "
                        "(is the text server running? make text-server)"
                    ) from exc
            except httpx.TimeoutException as exc:
                # Not retried: a slow local model would only be slower the second time.
                raise ProviderRequestError(f"{self.name}: timed out") from exc
            except httpx.HTTPError as exc:
                raise ProviderRequestError(
                    f"{self.name}: network error ({type(exc).__name__})"
                ) from exc
            else:
                if response.status_code == 200:
                    try:
                        return response.json()
                    except ValueError as exc:
                        raise ProviderRequestError(f"{self.name}: response is not JSON") from exc
                if response.status_code not in _RETRY_STATUS or last:
                    raise ProviderRequestError(
                        f"{self.name}: HTTP {response.status_code} {_error_text(response)}".strip(),
                        status_code=response.status_code,
                    )
            delay = min(2.0**attempt, 30.0)
            logger.warning(
                "text_request_retry",
                extra={"provider": self.name, "attempt": attempt + 1, "delay_seconds": delay},
            )
            self._sleep(delay)
        raise AssertionError("unreachable")  # pragma: no cover


def _error_text(response: httpx.Response) -> str:
    try:
        error = response.json().get("error")
        message = error.get("message") if isinstance(error, dict) else error
        return str(message or "")[:200]
    except (ValueError, AttributeError):
        return response.reason_phrase
