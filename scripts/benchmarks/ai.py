"""Lightweight local AI feasibility: whisper.cpp (speech-to-text) and llama.cpp (text).

Only small models are used (about 78 MB and 491 MB). Downloads are verified
against pinned SHA-256 hashes and stored in the workspace model cache.
"""

from __future__ import annotations

import difflib
import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from benchmarks.tools import Measurement, measured_run, require, run, sha256_file


@dataclass(frozen=True)
class Model:
    name: str
    url: str
    sha256: str
    size_bytes: int
    licence: str


WHISPER_TINY_EN = Model(
    name="ggml-tiny.en.bin",
    url="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.en.bin",
    sha256="921e4cf8686fdd993dcd081a5da5b6c365bfde1162e72b08d75ac75289920b1f",
    size_bytes=77_704_715,
    licence="MIT",
)
QWEN_05B_Q4 = Model(
    name="qwen2.5-0.5b-instruct-q4_k_m.gguf",
    url="https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/"
    "qwen2.5-0.5b-instruct-q4_k_m.gguf",
    sha256="74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
    size_bytes=491_400_032,
    licence="Apache-2.0",
)


def ensure_model(model: Model, model_dir: Path) -> Path:
    """Download once, verify the hash, and reuse on later runs."""
    model_dir.mkdir(parents=True, exist_ok=True)
    target = model_dir / model.name
    if target.exists() and sha256_file(target) == model.sha256:
        return target
    partial = target.with_suffix(target.suffix + ".part")
    run(["curl", "-fL", "--retry", "3", "-o", str(partial), model.url])
    actual = sha256_file(partial)
    if actual != model.sha256:
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"SHA-256 mismatch for {model.name}: {actual}")
    partial.replace(target)
    return target


_NUMBER_WORDS = {
    w: str(i)
    for i, w in enumerate(
        ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
    )
}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def _normalise(ref: list[str], hyp: list[str]) -> tuple[list[str], list[str]]:
    """Map number words to digits and join hypothesis pairs that form a reference word."""
    ref = [_NUMBER_WORDS.get(w, w) for w in ref]
    hyp = [_NUMBER_WORDS.get(w, w) for w in hyp]
    vocab, merged, i = set(ref), [], 0
    while i < len(hyp):
        if i + 1 < len(hyp) and hyp[i] + hyp[i + 1] in vocab and hyp[i] not in vocab:
            merged.append(hyp[i] + hyp[i + 1])
            i += 2
        else:
            merged.append(hyp[i])
            i += 1
    return ref, merged


def word_accuracy(reference: str, hypothesis: str, normalise: bool = False) -> float:
    """Share of reference words matched in order (1.0 = perfect).

    With ``normalise``, "2" matches "two" and "creator studio" matches "CreatorStudio",
    so formatting choices are not counted as recognition errors.
    """
    ref, hyp = _words(reference), _words(hypothesis)
    if not ref:
        return 0.0
    if normalise:
        ref, hyp = _normalise(ref, hyp)
    matcher = difflib.SequenceMatcher(a=ref, b=hyp, autojunk=False)
    return round(sum(block.size for block in matcher.get_matching_blocks()) / len(ref), 3)


def _whisper_binary() -> str:
    for name in ("whisper-cli", "whisper-cpp"):
        if shutil.which(name):
            return name
    return require("whisper-cli")


def whisper_benchmark(
    narration: Path, reference_text: str, model_dir: Path, work_dir: Path, threads: int
) -> dict[str, Any]:
    model = ensure_model(WHISPER_TINY_EN, model_dir)
    audio16 = work_dir / "narration-16k.wav"
    run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(narration),
            "-ac",
            "1",
            "-ar",
            "16000",
            str(audio16),
        ]
    )
    out_base = work_dir / "whisper"
    cmd = [
        _whisper_binary(),
        "-m",
        str(model),
        "-f",
        str(audio16),
        "-t",
        str(threads),
        "-nt",
        "-otxt",
        "-of",
        str(out_base),
    ]
    m = measured_run(cmd, work_dir / "whisper.log")
    text = Path(f"{out_base}.txt").read_text(encoding="utf-8").strip()
    audio_seconds = 30.0
    return {
        "model": WHISPER_TINY_EN.name,
        "model_mb": round(WHISPER_TINY_EN.size_bytes / 1_048_576, 1),
        "licence": WHISPER_TINY_EN.licence,
        "threads": threads,
        "measurement": _m(m),
        "realtime_factor": round(audio_seconds / m.wall_seconds, 2),
        "word_accuracy": word_accuracy(reference_text, text),
        "word_accuracy_normalised": word_accuracy(reference_text, text, normalise=True),
        "transcript": text,
    }


def parse_llama_bench(stdout: str) -> dict[str, float]:
    """Tokens per second for prompt processing and generation from ``-o json``."""
    rows = json.loads(stdout)
    result: dict[str, float] = {}
    for row in rows:
        if row.get("n_gen", 0) > 0:
            result["generation_tokens_per_s"] = round(float(row["avg_ts"]), 2)
        elif row.get("n_prompt", 0) > 0:
            result["prompt_tokens_per_s"] = round(float(row["avg_ts"]), 2)
    return result


def llama_benchmark(model_dir: Path, work_dir: Path, threads: int) -> dict[str, Any]:
    model = ensure_model(QWEN_05B_Q4, model_dir)
    require("llama-bench")
    cmd = [
        "llama-bench",
        "-m",
        str(model),
        "-p",
        "128",
        "-n",
        "64",
        "-t",
        str(threads),
        "-r",
        "3",
        "-o",
        "json",
    ]
    log = work_dir / "llama-bench.log"
    m = measured_run(cmd, log)
    stdout = (
        log.read_text(encoding="utf-8")
        .split("--- stdout ---\n", 1)[1]
        .split("\n--- stderr ---", 1)[0]
    )
    return {
        "model": QWEN_05B_Q4.name,
        "model_mb": round(QWEN_05B_Q4.size_bytes / 1_048_576, 1),
        "licence": QWEN_05B_Q4.licence,
        "threads": threads,
        "measurement": _m(m),
        **parse_llama_bench(stdout),
    }


def _m(m: Measurement) -> dict[str, float]:
    return {
        "wall_seconds": round(m.wall_seconds, 2),
        "cpu_percent_of_one_core": round(m.cpu_percent(), 1),
        "max_rss_mb": round(m.max_rss_bytes / 1_048_576, 1),
    }


def tool_versions() -> dict[str, str]:
    versions = {}
    for name, args in (("llama-bench", ["--version"]), ("whisper-cli", ["--help"])):
        if shutil.which(name):
            out = subprocess.run([name, *args], capture_output=True, text=True, check=False)
            first = (out.stdout or out.stderr).strip().splitlines()
            versions[name] = first[0] if first else ""
    return versions
