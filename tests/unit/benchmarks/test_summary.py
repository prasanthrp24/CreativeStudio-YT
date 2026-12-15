from benchmarks.run_all import summarise_runs, summary_markdown


def _run(wall: float, sha: str) -> dict[str, float | str]:
    return {
        "wall_seconds": wall,
        "cpu_percent_of_one_core": 250.0,
        "cpu_percent_of_machine": 62.5,
        "max_rss_mb": 200.0,
        "size_bytes": 2_000_000,
        "sha256": sha,
    }


def test_summarise_runs_median_range_and_identity() -> None:
    s = summarise_runs([_run(40, "a"), _run(50, "a"), _run(45, "a")])
    assert s["median_wall_seconds"] == 45
    assert (s["min_wall_seconds"], s["max_wall_seconds"]) == (40, 50)
    assert s["identical_output_across_runs"] is True
    assert summarise_runs([_run(40, "a")])["identical_output_across_runs"] is None


def test_summary_markdown_full_results() -> None:
    runs = [_run(40, "a"), _run(42, "a")]
    results = {
        "run_id": "X",
        "renders": [
            {
                "spec": {"name": "720p-x264-veryfast"},
                "runs": runs,
                "summary": summarise_runs(runs),
                "validation": [{"passed": True}, {"passed": True}],
            },
            {"spec": {"name": "broken"}, "error": "RuntimeError: boom"},
        ],
        "audio": {
            "ducking": {"checks": [{"passed": True, "name": "ducks", "detail": "8 dB"}]},
            "loudness": {"checks": [], "integrated_lufs": -16.8},
        },
        "ai": {
            "whisper": {
                "model": "tiny",
                "realtime_factor": 7.0,
                "word_accuracy": 0.875,
                "word_accuracy_normalised": 1.0,
                "measurement": {"max_rss_mb": 175},
            },
            "llama": {"error": "ToolMissingError: llama-bench"},
        },
        "remotion": {"error": "RuntimeError: Command failed (1)\ntraceback"},
        "host_state": {
            "start": {
                "load_avg": [1, 2, 3],
                "swap_used_mb": 10.0,
                "cpu_speed_limit_pct": 100,
                "top_processes": [{"name": "ffmpeg", "cpu_percent": 250.0}],
            }
        },
    }
    md = summary_markdown(results)
    assert "| 720p-x264-veryfast | 41.0 | 40-42 |" in md
    assert "| broken | error: RuntimeError: boom |" in md
    assert "normalised 1.0" in md
    assert "llama.cpp: error" in md
    assert "## Remotion" in md and "traceback" not in md
    assert "| start | 1/2/3 | 10.0 | 100 | ffmpeg (250.0%) |" in md


def test_summary_markdown_without_renders() -> None:
    md = summary_markdown({"run_id": "X", "renders": [], "audio": {}})
    assert "## Renders" not in md
