# ADR-0006: Provider foundation (research and text)

- Status: Accepted (plan approved by the user on 2026-12-15: "approved, start with the local model")
- Date: 2026-12-15
- Task: CS-006

## Context

Research (CS-007) and later script writing need two kinds of outside help: public
YouTube metadata and a text AI model. `AGENTS.md` asks for interchangeable
providers, keys only in environment variables, approval before local content goes
to external providers, quota tracking, caching, free options first and mocked
services in tests.

CS-003 measured only the speed of a 0.5B model on this Mac (Intel, 8 GB, no GPU).
Whether a small local model writes usable scripts was not known.

## Decision

- New package `packages/providers` (`creatorstudio_providers`), part of the
  modular monolith. It holds infrastructure only: no workflow or business rules.
- Two interfaces (Python Protocols):
  - `ResearchProvider`: `search_videos(...)` and `video_details(ids)`.
  - `TextProvider`: `generate(messages, max_tokens, temperature, json_schema)`.
  - `generate_structured(provider, messages, Model)` asks for JSON, sends the
    JSON schema (servers that support it constrain the output), validates with
    Pydantic and, if invalid, sends the errors back once for a correction.
- One adapter each:
  - **YouTube Data API v3**, public metadata only (no OAuth, no channel data).
    The key goes in the `X-Goog-Api-Key` header, never in a URL, log or error.
    Each call reserves its quota units first (search 100, video details 1) in a
    write-locked SQLite transaction and is refused when it would pass
    `CS_YOUTUBE_DAILY_QUOTA` (default 10,000, Google's free daily quota; the day
    ends at midnight Pacific time). Responses are cached for
    `CS_RESEARCH_CACHE_HOURS` (default 24), so a repeated search costs nothing.
  - **OpenAI-compatible chat API.** One adapter for llama.cpp's `llama-server`
    (default), Ollama, or a hosted service with the same protocol, selected by
    `CS_TEXT_BASE_URL`. Timeouts; up to `CS_TEXT_MAX_RETRIES` retries for
    connection errors and HTTP 429/5xx, not for timeouts (a slow local model
    would only be slower again). Logs record model, token counts and time,
    never prompts or replies.
- **External-call gate.** `CS_ALLOW_EXTERNAL_PROVIDERS` defaults to `false`.
  YouTube, and a text server that isn't on 127.0.0.1/localhost, are built only
  when it is `true`. Turning it on is the user's approval to send queries (and,
  for hosted text, prompt content) off the machine.
- **Local text default:** `llama-server` (already built for CS-003, MIT) with
  Qwen2.5 Instruct GGUF models (Apache-2.0), pinned by SHA-256
  (`make text-model`, `make text-server`). Default model: **Qwen2.5 1.5B
  Instruct Q4_K_M**, chosen from the CS-006 comparison below.
- Two new tables (migration 0002): `provider_usage` (units per provider and day)
  and `provider_cache` (request hash, response, expiry).
- `make providers-check` makes one cheap call per enabled provider. Unit tests
  use `httpx.MockTransport`; a test fixture makes any real HTTP call fail.

## Local model comparison (CS-006, measured 2026-12-15)

Same prompts through the app's provider (`scripts/benchmarks/text_quality.py`),
on a loaded Mac (load average about 6, 6.9 GB swap in use):

| Model | Script speed | Script | Video ideas (JSON) |
|---|---|---|---|
| Qwen2.5 0.5B | 13.0 tok/s, 12 s | Factually wrong (sky "reflects" water and clouds) | Valid JSON, but 2 of 3 ideas identical |
| Qwen2.5 1.5B | 6.4 tok/s, 34 s | Correct (Rayleigh scattering), clear structure | Valid JSON, 3 distinct ideas |

The 1.5B model is fast enough for drafts and much more accurate, so it is the
default. Neither is good enough to publish without review, and the 1.5B script
added stage directions it wasn't asked for. Larger models (3B+) would not fit
comfortably in 8 GB alongside the app.

## Alternatives considered

- **Ollama instead of llama-server.** Same models and the same API (the adapter
  works with both), but it is another install that Homebrew must build from
  source on macOS 12, and llama-server was already built and measured.
- **Official SDKs (google-api-python-client, openai).** Larger dependency trees
  for two simple HTTP calls; a hand-written adapter keeps the key handling and
  quota accounting in one visible place. httpx was already a test dependency.
- **ComfyUI.** For images, not text; planned for R2.

## Consequences

- Research works only with the user's own free YouTube key and the gate on.
  Without them the app still runs; providers report "not configured" or
  "disabled".
- A failed YouTube call keeps its reserved units (Google charges failed calls
  too), so the local count may be slightly higher than Google's. Usage made
  outside the app (for example in the Cloud Console) is not counted.
- The local text server is a separate process (`make text-server`), not part of
  `make dev`, because it uses 1-2 GB of memory on an 8 GB machine. Start it when
  needed.
- Prompts are passed in by callers; they will live in their own files when the
  agents arrive (CS-007+), as `AGENTS.md` §4 requires.
- Image, video and voice providers, and research screens, are later tasks.
