# packages/providers

Interchangeable research and text AI providers for CreatorStudio AI
(`creatorstudio_providers`). Design: [ADR-0006](../../docs/adr/0006-providers.md).

| Module | Contents |
|---|---|
| `research.py` | `ResearchProvider` interface, `VideoSummary`, `VideoDetails` |
| `text.py` | `TextProvider` interface, `TextMessage`, `TextResult`, `generate_structured` |
| `youtube.py` | YouTube Data API v3 adapter (quota ledger + cache) |
| `openai_compat.py` | OpenAI-compatible text adapter (llama-server, Ollama, hosted) |
| `store.py` | `UsageLedger` (daily quota) and `ResponseCache` (SQLite) |
| `factory.py` | Build providers from settings; external-call gate |
| `check.py`, `__main__.py` | `make providers-check` |

```python
from creatorstudio_providers import build_text_provider, TextMessage

provider = build_text_provider(settings)
result = provider.generate([TextMessage(role="user", content="Hello")], max_tokens=50)
```

Not implemented yet: image, video and voice providers.
