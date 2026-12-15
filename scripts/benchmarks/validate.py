"""Validate rendered output: container/stream properties, ducking and loudness."""

from __future__ import annotations

import json
import math
import re
import subprocess
import sys
from array import array
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from benchmarks.assets import Segment
from benchmarks.tools import run

SAMPLE_RATE = 48_000
MIN_DUCKING_DB = 6.0  # music must drop at least this much under narration
MAX_GAP_DUCKING_DB = 2.0  # and recover to within this much between lines
MAX_TRUE_PEAK_DBTP = -1.0


@dataclass
class Check:
    name: str
    passed: bool
    detail: str


def probe(path: Path) -> dict[str, Any]:
    out = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    )
    return json.loads(out.stdout)


def _fps(rate: str) -> float:
    num, _, den = rate.partition("/")
    return float(num) / float(den or 1)


def check_streams(
    info: dict[str, Any],
    width: int,
    height: int,
    duration: float = 30.0,
    expect_audio: bool = True,
) -> list[Check]:
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    actual = float(info.get("format", {}).get("duration", 0))
    fps = _fps(video.get("avg_frame_rate", "0/1"))
    checks = [
        Check(
            "video codec is H.264", video.get("codec_name") == "h264", str(video.get("codec_name"))
        ),
        Check(
            f"resolution is {width}x{height}",
            (video.get("width"), video.get("height")) == (width, height),
            f"{video.get('width')}x{video.get('height')}",
        ),
        Check("frame rate is 30 fps", abs(fps - 30) < 0.01, f"{fps:.3f}"),
        Check(
            "pixel format is yuv420p", video.get("pix_fmt") == "yuv420p", str(video.get("pix_fmt"))
        ),
        Check(
            f"duration is {duration:.0f} s ± 0.1", abs(actual - duration) <= 0.1, f"{actual:.3f} s"
        ),
    ]
    if expect_audio:
        checks += [
            Check(
                "audio codec is AAC", audio.get("codec_name") == "aac", str(audio.get("codec_name"))
            ),
            Check(
                "audio is 48 kHz stereo",
                audio.get("sample_rate") == "48000" and audio.get("channels") == 2,
                f"{audio.get('sample_rate')} Hz, {audio.get('channels')} ch",
            ),
        ]
    return checks


def decode_mono(path: Path) -> array[int]:
    """Decode audio to 48 kHz mono signed 16-bit samples."""
    result = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-f",
            "s16le",
            "-",
        ],
        capture_output=True,
        check=True,
    )
    samples = array("h")
    samples.frombytes(result.stdout)
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def rms_db(samples: array[int], start: float, end: float, rate: int = SAMPLE_RATE) -> float:
    window = samples[int(start * rate) : int(end * rate)]
    if not window:
        return float("-inf")
    mean_square = sum(s * s for s in window) / len(window)
    return 20 * math.log10(math.sqrt(mean_square) / 32768) if mean_square else float("-inf")


def ducking_windows(
    segments: list[Segment],
    music_end: float = 28.0,
    attack: float = 0.3,
    release: float = 1.0,
    tail: float = 0.1,
    min_length: float = 0.5,
) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """(narration windows, gap windows), trimmed to skip compressor attack/release."""
    speech, gaps = [], []
    for i, seg in enumerate(segments):
        speech.append((seg.start + attack, seg.end - tail))
        gap_end = segments[i + 1].start - tail if i + 1 < len(segments) else music_end
        gaps.append((seg.end + release, gap_end))

    def keep(windows: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [(round(a, 3), round(b, 3)) for a, b in windows if b - a >= min_length]

    return keep(speech), keep(gaps)


def ducking_report(dry_music: Path, ducked_music: Path, segments: list[Segment]) -> dict[str, Any]:
    """Compare ducked vs dry music level in each window (positive dB = quieter)."""
    dry, ducked = decode_mono(dry_music), decode_mono(ducked_music)
    speech, gaps = ducking_windows(segments)

    def reduction(windows: list[tuple[float, float]]) -> list[dict[str, float]]:
        return [
            {
                "start": a,
                "end": b,
                "reduction_db": round(rms_db(dry, a, b) - rms_db(ducked, a, b), 2),
            }
            for a, b in windows
        ]

    speech_r, gap_r = reduction(speech), reduction(gaps)
    min_speech = min(w["reduction_db"] for w in speech_r)
    max_gap = max(w["reduction_db"] for w in gap_r)
    return {
        "speech_windows": speech_r,
        "gap_windows": gap_r,
        "min_reduction_under_narration_db": min_speech,
        "max_reduction_between_lines_db": max_gap,
        "checks": [
            asdict(
                Check(
                    f"music ducks ≥ {MIN_DUCKING_DB} dB under narration",
                    min_speech >= MIN_DUCKING_DB,
                    f"min {min_speech} dB",
                )
            ),
            asdict(
                Check(
                    f"music recovers to within {MAX_GAP_DUCKING_DB} dB between lines",
                    max_gap <= MAX_GAP_DUCKING_DB,
                    f"max {max_gap} dB",
                )
            ),
        ],
    }


_LOUDNESS = re.compile(r"I:\s+(-?[\d.]+|-inf) LUFS")
_TRUE_PEAK = re.compile(r"True peak:\s+Peak:\s+(-?[\d.]+|-inf) dBFS", re.S)


def parse_ebur128(stderr: str) -> tuple[float, float]:
    """(integrated loudness LUFS, true peak dBTP) from the ebur128 summary."""
    loud = _LOUDNESS.findall(stderr)
    peak = _TRUE_PEAK.findall(stderr)
    if not loud or not peak:
        raise ValueError("ebur128 summary not found")
    return float(loud[-1]), float(peak[-1])


def loudness_report(path: Path) -> dict[str, Any]:
    result = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(path),
            "-map",
            "0:a",
            "-af",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    lufs, true_peak = parse_ebur128(result.stderr)
    return {
        "integrated_lufs": lufs,
        "true_peak_dbtp": true_peak,
        "checks": [
            asdict(
                Check(
                    f"true peak ≤ {MAX_TRUE_PEAK_DBTP} dBTP (no clipping)",
                    true_peak <= MAX_TRUE_PEAK_DBTP,
                    f"{true_peak} dBTP",
                )
            ),
        ],
    }
