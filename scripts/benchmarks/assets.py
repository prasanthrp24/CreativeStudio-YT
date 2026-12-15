"""Generate deterministic test inputs: three images, narration and music.

Everything is synthesised locally (FFmpeg test sources and macOS ``say``),
so there are no licensing questions and no network access.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from benchmarks.tools import require, run

DURATION_SECONDS = 30.0
SAMPLE_RATE = 48_000

# FFmpeg test sources; each yields a distinct, detailed still image.
IMAGE_SOURCES: tuple[str, ...] = (
    "gradients=s=1920x1080:c0=0x1e3a8a:c1=0xf97316:x0=0:y0=0:x1=1920:y1=1080:seed=1,"
    "drawgrid=w=160:h=160:t=2:c=white@0.35",
    "mandelbrot=s=1920x1080:maxiter=256:start_scale=1.5",
    "testsrc2=s=1920x1080",
)

NARRATION_LINES: tuple[tuple[float, str], ...] = (
    (1.0, "Welcome to the CreatorStudio rendering benchmark. This is scene one."),
    (11.0, "Scene two pans slowly across the image while the music ducks."),
    (21.0, "Scene three zooms out. The music returns when the narration stops."),
)

# Two alternating chords (A minor, F major), 5 s each, gentle tremolo.
_CHORD_A = "sin(2*PI*220*t)+sin(2*PI*261.63*t)+sin(2*PI*329.63*t)"
_CHORD_F = "sin(2*PI*174.61*t)+sin(2*PI*220*t)+sin(2*PI*261.63*t)"
MUSIC_EXPR = f"0.12*(0.85+0.15*sin(2*PI*0.5*t))*if(lt(mod(t,10),5),{_CHORD_A},{_CHORD_F})"


@dataclass
class Segment:
    start: float
    end: float
    text: str


@dataclass
class Assets:
    images: list[str]
    narration: str
    music: str
    segments: list[Segment]
    narration_source: str  # "macos-say" or "synthetic-tone"

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def load(cls, path: Path) -> Assets:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["segments"] = [Segment(**s) for s in data["segments"]]
        return cls(**data)


def probe_duration(path: Path) -> float:
    out = run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
    )
    return float(out.stdout.strip())


def make_images(out_dir: Path) -> list[Path]:
    paths = []
    for index, source in enumerate(IMAGE_SOURCES, start=1):
        path = out_dir / f"scene{index}.png"
        run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                source,
                "-frames:v",
                "1",
                str(path),
            ]
        )
        paths.append(path)
    return paths


def _speak(text: str, path: Path) -> None:
    run(["say", "-o", str(path), text])


def _tone_line(seconds: float, path: Path) -> None:
    """Speech-like fallback: a 180 Hz tone with 4 Hz 'syllable' modulation."""
    expr = "0.3*sin(2*PI*180*t)*(0.5+0.5*sin(2*PI*4*t))"
    run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"aevalsrc='{expr}':s={SAMPLE_RATE}:d={seconds}",
            str(path),
        ]
    )


def make_narration(out_dir: Path) -> tuple[Path, list[Segment], str]:
    use_say = shutil.which("say") is not None
    lines: list[Path] = []
    segments: list[Segment] = []
    for index, (start, text) in enumerate(NARRATION_LINES, start=1):
        path = out_dir / f"line{index}.{'aiff' if use_say else 'wav'}"
        if use_say:
            _speak(text, path)
        else:
            _tone_line(5.0, path)
        lines.append(path)
        segments.append(Segment(start=start, end=round(start + probe_duration(path), 3), text=text))

    delays = "".join(
        f"[{i}:a]aresample={SAMPLE_RATE},adelay={int(seg.start * 1000)}:all=1[l{i}];"
        for i, seg in enumerate(segments)
    )
    mix = "".join(f"[l{i}]" for i in range(len(segments)))
    graph = (
        f"{delays}{mix}amix=inputs={len(segments)}:normalize=0:duration=longest,"
        f"apad=whole_dur={DURATION_SECONDS},atrim=0:{DURATION_SECONDS},"
        "aformat=sample_fmts=s16:channel_layouts=stereo[out]"
    )
    narration = out_dir / "narration.wav"
    inputs = [arg for p in lines for arg in ("-i", str(p))]
    run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            *inputs,
            "-filter_complex",
            graph,
            "-map",
            "[out]",
            "-ar",
            str(SAMPLE_RATE),
            str(narration),
        ]
    )
    return narration, segments, "macos-say" if use_say else "synthetic-tone"


def make_music(out_dir: Path) -> Path:
    music = out_dir / "music.wav"
    src = f"aevalsrc='{MUSIC_EXPR}|{MUSIC_EXPR}':s={SAMPLE_RATE}:d={DURATION_SECONDS}"
    run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            src,
            "-af",
            f"afade=t=in:d=1,afade=t=out:st={DURATION_SECONDS - 2}:d=2",
            "-sample_fmt",
            "s16",
            str(music),
        ]
    )
    return music


def generate(out_dir: Path) -> Assets:
    require("ffmpeg")
    require("ffprobe")
    out_dir.mkdir(parents=True, exist_ok=True)
    images = make_images(out_dir)
    narration, segments, source = make_narration(out_dir)
    music = make_music(out_dir)
    assets = Assets(
        images=[str(p) for p in images],
        narration=str(narration),
        music=str(music),
        segments=segments,
        narration_source=source,
    )
    (out_dir / "assets.json").write_text(assets.to_json(), encoding="utf-8")
    return assets
