"""``render.sample``: a short 720p H.264/AAC clip from FFmpeg's test sources.

Proves the render pipeline end to end (queue -> FFmpeg -> FFprobe -> asset)
without any project media. The timeline renderer comes in a later task.
"""

import logging
import os
import uuid
from pathlib import Path
from typing import ClassVar

from creatorstudio_core.jobs import NewAsset
from creatorstudio_core.jobs.payloads import RENDER_SAMPLE, RenderSamplePayload
from creatorstudio_worker import media
from creatorstudio_worker.handlers.base import HandlerResult, JobContext, PermanentJobError

logger = logging.getLogger(__name__)

WIDTH, HEIGHT, FPS = 1280, 720, 30
LICENCE = "Self-generated test pattern (FFmpeg testsrc2 and sine sources)"


def output_path(workspace: Path, project_id: str, job_id: str) -> Path:
    """Exports folder of the project. IDs must be UUIDs, so no path tricks."""
    for value in (project_id, job_id):
        uuid.UUID(value)  # raises ValueError for anything else
    path = (workspace / "projects" / project_id / "exports" / f"sample-{job_id}.mp4").resolve()
    if not path.is_relative_to(workspace.resolve()):
        raise PermanentJobError("output path escapes the workspace")
    return path


def ffmpeg_args(duration: float, out: Path) -> list[str]:
    d = f"{duration:.3f}"
    return [
        "-y",
        "-f", "lavfi", "-i", f"testsrc2=size={WIDTH}x{HEIGHT}:rate={FPS}:duration={d}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={d}",
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ac", "2",
        "-t", d, "-movflags", "+faststart",
        "-f", "mp4", str(out),
    ]  # fmt: skip


def check_output(info: dict[str, object], duration: float) -> None:
    streams = info.get("streams")
    if not isinstance(streams, list):
        raise PermanentJobError("FFprobe returned no streams")
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    fmt = info.get("format")
    actual = float(fmt.get("duration", 0)) if isinstance(fmt, dict) else 0.0
    problems = []
    if (video.get("codec_name"), video.get("width"), video.get("height")) != (
        "h264",
        WIDTH,
        HEIGHT,
    ):
        problems.append(f"video {video}")
    if audio.get("codec_name") != "aac":
        problems.append(f"audio {audio}")
    if abs(actual - duration) > 0.1:
        problems.append(f"duration {actual} s, expected {duration} s")
    if problems:
        raise PermanentJobError("render check failed: " + "; ".join(problems))


class RenderSampleHandler:
    job_type: ClassVar[str] = RENDER_SAMPLE
    payload_model: ClassVar[type[RenderSamplePayload]] = RenderSamplePayload

    def run(self, payload: RenderSamplePayload, ctx: JobContext) -> HandlerResult:
        if ctx.project_id is None:
            raise PermanentJobError("render.sample needs a project")
        try:
            final = output_path(ctx.workspace, ctx.project_id, ctx.job_id)
        except ValueError as exc:
            raise PermanentJobError(f"invalid id: {exc}") from exc
        final.parent.mkdir(parents=True, exist_ok=True)
        # Leftovers of earlier attempts (their FFmpeg was stopped at worker start).
        for old in final.parent.glob(f"{final.stem}.attempt*.part.mp4"):
            old.unlink(missing_ok=True)
        # One file per attempt, so two attempts can never write the same file.
        partial = final.with_name(f"{final.stem}.attempt{ctx.attempt}.part.mp4")
        duration = payload.duration_seconds
        try:
            media.run_ffmpeg(
                ctx.settings.ffmpeg_path, ffmpeg_args(duration, partial), duration, ctx
            )
            check_output(media.probe(ctx.settings.ffprobe_path, partial), duration)
            os.replace(partial, final)  # only complete, checked files get the final name
        finally:
            partial.unlink(missing_ok=True)

        relative = final.relative_to(ctx.workspace.resolve()).as_posix()
        size = final.stat().st_size
        asset = NewAsset(
            type="video",
            path=relative,
            sha256=media.sha256_file(final),
            size_bytes=size,
            source="render",
            licence=LICENCE,
            details={
                "preset": payload.preset,
                "width": WIDTH,
                "height": HEIGHT,
                "fps": FPS,
                "duration_seconds": duration,
                "video_codec": "h264",
                "audio_codec": "aac",
            },
        )
        logger.info("render_sample_done", extra={"job_id": ctx.job_id, "path": relative})
        return HandlerResult(
            data={"path": relative, "size_bytes": size, "duration_seconds": duration},
            assets=[asset],
        )
