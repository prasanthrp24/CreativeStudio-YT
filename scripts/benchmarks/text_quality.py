"""Compare local text models for script writing (CS-006).

For each model: start llama-server on 127.0.0.1, then through the app's own
OpenAI-compatible provider (1) write a short video script and (2) produce
structured JSON (video ideas) validated with Pydantic. Speed is measured;
quality is for a person to judge, so the full texts go in the report.

    PYTHONPATH=scripts ~/.venvs/creatorstudio/bin/python -m benchmarks.text_quality

Report: <workspace>/exports/benchmarks/text-quality-<time>.{json,md}
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field

from benchmarks.system_info import host_state
from creatorstudio_providers.errors import ProviderError
from creatorstudio_providers.openai_compat import OpenAICompatibleTextProvider
from creatorstudio_providers.text import TextMessage, generate_structured

MODELS = {
    "qwen2.5-0.5b": "qwen2.5-0.5b-instruct-q4_k_m.gguf",
    "qwen2.5-1.5b": "qwen2.5-1.5b-instruct-q4_k_m.gguf",
}

SYSTEM = "You write clear, accurate, original scripts for YouTube videos."
SCRIPT_PROMPT = (
    "Write a 60-second YouTube Shorts script (about 150 words) explaining why the sky "
    "is blue, for curious teenagers. Start with a one-line hook, give three short "
    "points, and end with a call to action. Write only the words to be spoken."
)
IDEAS_PROMPT = (
    "Suggest 3 YouTube video ideas about home composting for beginners. For each give "
    "a title (under 70 characters), a one-sentence hook, and the angle that makes it "
    "different. Reply with JSON only."
)


class VideoIdea(BaseModel):
    title: str = Field(min_length=5, max_length=100)
    hook: str = Field(min_length=10)
    angle: str = Field(min_length=5)


class VideoIdeas(BaseModel):
    ideas: list[VideoIdea] = Field(min_length=3, max_length=3)


def wait_ready(base: str, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{base}/health", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(1)
    raise TimeoutError(f"llama-server not ready after {timeout:.0f}s")


def run_model(
    name: str, model_path: Path, server: Path, port: int, log_dir: Path
) -> dict[str, Any]:
    log = (log_dir / f"llama-server-{name}.log").open("w")
    proc = subprocess.Popen(
        [
            str(server),
            "-m",
            str(model_path),
            "--alias",
            name,
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "-c",
            "4096",
            "--no-ui",
            "--cors-origins",
            "localhost",
        ],
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    base = f"http://127.0.0.1:{port}"
    entry: dict[str, Any] = {
        "model": name,
        "file": model_path.name,
        "size_mb": round(model_path.stat().st_size / 1e6),
    }
    try:
        started = time.monotonic()
        wait_ready(base, timeout=300)
        entry["load_seconds"] = round(time.monotonic() - started, 1)
        entry["host_before"] = host_state()
        provider = OpenAICompatibleTextProvider(
            f"{base}/v1", model=name, timeout_seconds=900, max_retries=0
        )
        try:
            script = provider.generate(
                [
                    TextMessage(role="system", content=SYSTEM),
                    TextMessage(role="user", content=SCRIPT_PROMPT),
                ],
                max_tokens=400,
                temperature=0.7,
            )
            entry["script"] = _result(script) | {"words": len(script.text.split())}
            try:
                ideas, replies = generate_structured(
                    provider,
                    [
                        TextMessage(role="system", content=SYSTEM),
                        TextMessage(role="user", content=IDEAS_PROMPT),
                    ],
                    VideoIdeas,
                    max_tokens=600,
                    attempts=2,
                )
                entry["ideas"] = {
                    "valid": True,
                    "attempts": len(replies),
                    "parsed": ideas.model_dump(),
                    **_totals(replies),
                }
            except ProviderError as exc:
                entry["ideas"] = {"valid": False, "error": str(exc)}
        finally:
            provider.close()
        entry["host_after"] = host_state()
    except (ProviderError, TimeoutError) as exc:
        entry["error"] = str(exc)
    finally:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        log.close()
    return entry


def _result(r: Any) -> dict[str, Any]:
    return {
        "text": r.text,
        "seconds": r.duration_seconds,
        "prompt_tokens": r.prompt_tokens,
        "completion_tokens": r.completion_tokens,
        "finish_reason": r.finish_reason,
        "tokens_per_second": round(r.tokens_per_second or 0, 2),
    }


def _totals(replies: list[Any]) -> dict[str, Any]:
    seconds = sum(r.duration_seconds for r in replies)
    tokens = sum(r.completion_tokens or 0 for r in replies)
    return {
        "seconds": round(seconds, 1),
        "completion_tokens": tokens,
        "tokens_per_second": round(tokens / seconds, 2) if seconds else None,
        "raw_replies": [r.text for r in replies],
    }


def markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Local text model comparison ({report['started_at']})",
        "",
        "Run through the app's OpenAI-compatible provider against llama-server "
        f"({report['server_version']}). Quality is for a person to judge.",
        "",
        "| Model | Size | Load | Script tok/s | Script time | Words | Ideas JSON | Ideas time |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for e in report["results"]:
        if "error" in e:
            lines.append(f"| {e['model']} | {e['size_mb']} MB | failed: {e['error']} | | | | | |")
            continue
        s, i = e["script"], e["ideas"]
        ideas = f"valid ({i['attempts']} attempt(s))" if i["valid"] else "invalid"
        ideas_time = f"{i['seconds']} s" if i.get("valid") else "-"
        lines.append(
            f"| {e['model']} | {e['size_mb']} MB | {e['load_seconds']} s | "
            f"{s['tokens_per_second']} | {s['seconds']:.0f} s | {s['words']} | "
            f"{ideas} | {ideas_time} |"
        )
    for e in report["results"]:
        if "error" in e:
            continue
        host = e["host_before"]
        lines += [
            "",
            f"## {e['model']}",
            "",
            f"Host before: load {host['load_avg']}, swap {host.get('swap_used_mb')} MB, "
            f"CPU limit {host.get('cpu_speed_limit_pct')}%",
            "",
            "### Script",
            "",
            *[f"> {line}" if line else ">" for line in e["script"]["text"].strip().splitlines()],
            "",
            "### Video ideas (structured output)",
            "",
        ]
        if e["ideas"]["valid"]:
            for idea in e["ideas"]["parsed"]["ideas"]:
                lines.append(f"- **{idea['title']}**: {idea['hook']} _({idea['angle']})_")
        else:
            lines.append(f"Invalid: {e['ideas'].get('error')}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    parser.add_argument("--port", type=int, default=8091)
    args = parser.parse_args()

    workspace = Path(os.environ.get("CS_WORKSPACE_DIR", Path.home() / "CreatorStudio/workspace"))
    server = Path(
        os.environ.get("CS_LLAMA_SERVER", Path.home() / "CreatorStudio/tools/bin/llama-server")
    )
    out_dir = workspace / "exports" / "benchmarks"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    version = subprocess.run(
        [str(server), "--version"], capture_output=True, text=True, check=False
    )
    report: dict[str, Any] = {
        "started_at": stamp,
        "server_version": (version.stdout + version.stderr).strip().splitlines()[0],
        "prompts": {"system": SYSTEM, "script": SCRIPT_PROMPT, "ideas": IDEAS_PROMPT},
        "results": [],
    }
    for name in args.models:
        path = workspace / "cache" / "models" / MODELS[name]
        if not path.exists():
            print(f"{name}: model missing, run: make text-model MODEL={name}")
            return 1
        print(f"{name}: running...", flush=True)
        report["results"].append(run_model(name, path, server, args.port, out_dir))
        (out_dir / f"text-quality-{stamp}.json").write_text(json.dumps(report, indent=2))
    md = out_dir / f"text-quality-{stamp}.md"
    md.write_text(markdown(report))
    print(f"Report: {md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
