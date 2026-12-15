"""Build the FFmpeg command for the 30-second sample video.

Three scenes with still-image camera motion (zoom in, pan, zoom out), joined
by two transitions (fade, slide). Narration is mixed over background music,
which is ducked with a sidechain compressor and protected by a limiter.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

FPS = 30
SCENE_FRAMES = 320  # 3 x 320 - 2 x 30 = 900 frames = 30.0 s
TRANSITION_FRAMES = 30
TRANSITIONS = ("fade", "slideleft")
MOTIONS = ("zoom_in", "pan", "zoom_out")
ZOOM = 0.15
UPSCALE = 2  # render motion from a 2x source to avoid zoompan jitter

# Ducking (ADD §9): threshold, ratio, attack, release; limiter keeps peaks below -2 dBFS.
DUCKING = {"threshold": 0.03, "ratio": 8, "attack": 20, "release": 400}
LIMIT_LINEAR = 0.794  # -2 dBFS: headroom for AAC encoding overshoot


@dataclass(frozen=True)
class RenderSpec:
    name: str
    width: int
    height: int
    encoder: str  # "libx264" or "h264_videotoolbox"
    preset: str | None = None  # libx264 only
    crf: int = 23  # libx264 only
    bitrate: str | None = None  # hardware encoders

    def video_args(self) -> list[str]:
        if self.encoder == "libx264":
            return [
                "-c:v",
                "libx264",
                "-preset",
                self.preset or "medium",
                "-crf",
                str(self.crf),
                "-profile:v",
                "high",
                "-pix_fmt",
                "yuv420p",
            ]
        return [
            "-c:v",
            self.encoder,
            "-b:v",
            self.bitrate or "6M",
            "-profile:v",
            "high",
            "-pix_fmt",
            "yuv420p",
        ]


def default_matrix(include_videotoolbox: bool) -> list[RenderSpec]:
    specs = [
        RenderSpec("720p-x264-veryfast", 1280, 720, "libx264", preset="veryfast"),
        RenderSpec("720p-x264-medium", 1280, 720, "libx264", preset="medium"),
        RenderSpec("1080p-x264-veryfast", 1920, 1080, "libx264", preset="veryfast"),
        RenderSpec("1080p-x264-medium", 1920, 1080, "libx264", preset="medium"),
    ]
    if include_videotoolbox:
        specs += [
            RenderSpec("720p-videotoolbox", 1280, 720, "h264_videotoolbox", bitrate="4M"),
            RenderSpec("1080p-videotoolbox", 1920, 1080, "h264_videotoolbox", bitrate="8M"),
        ]
    return specs


def motion_exprs(kind: str, frames: int = SCENE_FRAMES) -> tuple[str, str, str]:
    """zoompan (zoom, x, y) expressions for one camera move."""
    last = frames - 1
    centre_x, centre_y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if kind == "zoom_in":
        return f"1+{ZOOM}*on/{last}", centre_x, centre_y
    if kind == "pan":
        return f"{1 + ZOOM}", f"(iw-iw/zoom)*on/{last}", centre_y
    if kind == "zoom_out":
        return f"{1 + ZOOM}-{ZOOM}*on/{last}", centre_x, centre_y
    raise ValueError(f"unknown motion: {kind}")


def xfade_offsets(scenes: int = 3) -> list[float]:
    """Start time (s) of each transition on the growing output timeline."""
    step = (SCENE_FRAMES - TRANSITION_FRAMES) / FPS
    return [round(step * (i + 1), 6) for i in range(scenes - 1)]


def total_duration(scenes: int = 3) -> float:
    return (scenes * SCENE_FRAMES - (scenes - 1) * TRANSITION_FRAMES) / FPS


def video_graph(width: int, height: int) -> str:
    parts = []
    for i, kind in enumerate(MOTIONS):
        z, x, y = motion_exprs(kind)
        parts.append(
            f"[{i}:v]scale={width * UPSCALE}:{height * UPSCALE},"
            f"zoompan=z='{z}':x='{x}':y='{y}':d={SCENE_FRAMES}:s={width}x{height}:fps={FPS},"
            f"setsar=1,format=yuv420p[v{i}]"
        )
    duration = TRANSITION_FRAMES / FPS
    previous = "v0"
    for i, (transition, offset) in enumerate(zip(TRANSITIONS, xfade_offsets(), strict=True), 1):
        out = "vout" if i == len(TRANSITIONS) else f"x{i}"
        parts.append(
            f"[{previous}][v{i}]xfade=transition={transition}:duration={duration}:offset={offset}[{out}]"
        )
        previous = out
    return ";".join(parts)


def audio_graph(narration_input: int, music_input: int, stem_only: bool = False) -> str:
    """Mix narration over ducked music. ``stem_only`` outputs just the ducked music.

    Inputs are padded one second past the timeline and trimmed back after the
    limiter. Without that, how the compressor and limiter flush at end-of-stream
    depends on thread timing, and the last ~0.2 s differed between runs.
    """
    fmt = "aformat=sample_rates=48000:channel_layouts=stereo"
    end = f"{total_duration():.3f}"
    pad = f"apad=whole_dur={total_duration() + 1:.3f}"
    d = DUCKING
    graph = (
        f"[{narration_input}:a]{fmt},{pad},asplit=2[nsc][nmix];"
        f"[{music_input}:a]{fmt},{pad}[mus];"
        f"[mus][nsc]sidechaincompress=threshold={d['threshold']}:ratio={d['ratio']}:"
        f"attack={d['attack']}:release={d['release']}:makeup=1[duck]"
    )
    if stem_only:
        return graph + f";[nmix]anullsink;[duck]atrim=end={end}[aout]"
    return (
        graph + ";[nmix][duck]amix=inputs=2:normalize=0:duration=first,"
        f"alimiter=limit={LIMIT_LINEAR}:level=false,atrim=end={end}[aout]"
    )


_COMMON = ["-hide_banner", "-loglevel", "error", "-nostats", "-y"]
_BITEXACT = [
    "-map_metadata",
    "-1",
    "-fflags",
    "+bitexact",
    "-flags:v",
    "+bitexact",
    "-flags:a",
    "+bitexact",
]


def build_command(
    spec: RenderSpec, images: list[str], narration: str, music: str, output: Path
) -> list[str]:
    if len(images) != len(MOTIONS):
        raise ValueError(f"expected {len(MOTIONS)} images, got {len(images)}")
    inputs = [arg for path in (*images, narration, music) for arg in ("-i", path)]
    graph = video_graph(spec.width, spec.height) + ";" + audio_graph(3, 4)
    return [
        "ffmpeg",
        *_COMMON,
        *inputs,
        "-filter_complex",
        graph,
        "-map",
        "[vout]",
        "-map",
        "[aout]",
        *spec.video_args(),
        "-r",
        str(FPS),
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-t",
        f"{total_duration():.3f}",
        "-movflags",
        "+faststart",
        *_BITEXACT,
        str(output),
    ]


def build_stem_command(narration: str, music: str, output: Path) -> list[str]:
    """Render only the ducked music track (WAV) for ducking validation."""
    return [
        "ffmpeg",
        *_COMMON,
        "-i",
        narration,
        "-i",
        music,
        "-filter_complex",
        audio_graph(0, 1, stem_only=True),
        "-map",
        "[aout]",
        "-c:a",
        "pcm_s16le",
        str(output),
    ]
