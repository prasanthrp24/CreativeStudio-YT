from benchmarks.text_quality import VideoIdeas, markdown

HOST = {"load_avg": [1.0, 1.0, 1.0], "swap_used_mb": 10.0, "cpu_speed_limit_pct": 100}


def test_markdown_lists_speeds_texts_and_failures() -> None:
    report = {
        "started_at": "20261215T000000Z",
        "server_version": "version: 1",
        "results": [
            {
                "model": "qwen2.5-1.5b",
                "size_mb": 1117,
                "load_seconds": 4.2,
                "host_before": HOST,
                "script": {
                    "text": "Hook line\n\nPoint one",
                    "tokens_per_second": 3.1,
                    "seconds": 60.0,
                    "words": 4,
                },
                "ideas": {
                    "valid": True,
                    "attempts": 1,
                    "seconds": 30.0,
                    "parsed": {
                        "ideas": [{"title": "Compost 101", "hook": "Start now", "angle": "cheap"}]
                    },
                },
            },
            {"model": "qwen2.5-0.5b", "size_mb": 491, "error": "not ready"},
        ],
    }
    text = markdown(report)
    assert (
        "| qwen2.5-1.5b | 1117 MB | 4.2 s | 3.1 | 60 s | 4 | valid (1 attempt(s)) | 30.0 s |"
        in text
    )
    assert "> Hook line\n>\n> Point one" in text
    assert "- **Compost 101**: Start now _(cheap)_" in text
    assert "failed: not ready" in text


def test_ideas_schema_requires_three() -> None:
    idea = {"title": "Title", "hook": "A hook sentence", "angle": "angle"}
    assert len(VideoIdeas.model_validate({"ideas": [idea] * 3}).ideas) == 3
