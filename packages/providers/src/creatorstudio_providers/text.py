"""Text provider interface and structured (JSON) output with validation."""

import json
import re
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ValidationError

from creatorstudio_providers.errors import StructuredOutputError

Role = Literal["system", "user", "assistant"]


class TextMessage(BaseModel):
    role: Role
    content: str


class TextResult(BaseModel):
    text: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    duration_seconds: float
    finish_reason: str | None = None

    @property
    def tokens_per_second(self) -> float | None:
        if not self.completion_tokens or self.duration_seconds <= 0:
            return None
        return self.completion_tokens / self.duration_seconds


class TextProvider(Protocol):
    name: str

    def generate(
        self,
        messages: list[TextMessage],
        *,
        max_tokens: int = 512,
        temperature: float = 0.7,
        json_schema: dict[str, Any] | None = None,
    ) -> TextResult: ...


_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def extract_json(text: str) -> Any:
    """Parse JSON from a model reply, tolerating code fences and leading chatter."""
    stripped = text.strip()
    fenced = _FENCE.match(stripped)
    if fenced:
        stripped = fenced.group(1)
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass
    starts = [i for i in (stripped.find("{"), stripped.find("[")) if i >= 0]
    if not starts:
        raise ValueError("reply contains no JSON")
    decoded, _ = json.JSONDecoder().raw_decode(stripped[min(starts) :])
    return decoded


def generate_structured[T: BaseModel](
    provider: TextProvider,
    messages: list[TextMessage],
    output_model: type[T],
    *,
    max_tokens: int = 1024,
    temperature: float = 0.2,
    attempts: int = 2,
) -> tuple[T, list[TextResult]]:
    """Ask for JSON matching ``output_model`` and validate it.

    The JSON schema is sent to the server (servers that support it constrain the
    output to it). If the reply is still invalid, the errors are sent back once
    so the model can correct itself. Returns the parsed model and every reply.
    """
    schema = output_model.model_json_schema()
    conversation = list(messages)
    results: list[TextResult] = []
    problem = ""
    for _ in range(max(1, attempts)):
        result = provider.generate(
            conversation, max_tokens=max_tokens, temperature=temperature, json_schema=schema
        )
        results.append(result)
        try:
            return output_model.model_validate(extract_json(result.text)), results
        except (ValueError, ValidationError) as exc:
            problem = _describe(exc)
        conversation = [
            *conversation,
            TextMessage(role="assistant", content=result.text),
            TextMessage(
                role="user",
                content=f"That reply was not valid: {problem}. "
                "Reply again with only the corrected JSON.",
            ),
        ]
    raise StructuredOutputError(
        f"no valid {output_model.__name__} after {len(results)} attempts: {problem}"
    )


def _describe(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        parts = [
            f"{'.'.join(str(p) for p in err['loc']) or 'root'}: {err['msg']}"
            for err in exc.errors()[:5]
        ]
        return "; ".join(parts)
    return str(exc)[:300]
