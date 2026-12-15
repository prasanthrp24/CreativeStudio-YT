from pathlib import Path

import pytest

from benchmarks import render


def test_timeline_is_exactly_30_seconds() -> None:
    assert render.total_duration() == 30.0
    assert render.xfade_offsets() == [pytest.approx(9.666667), pytest.approx(19.333333)]


@pytest.mark.parametrize(
    ("kind", "zoom_start", "zoom_end"),
    [("zoom_in", 1.0, 1.15), ("pan", 1.15, 1.15), ("zoom_out", 1.15, 1.0)],
)
def test_motion_zoom_range(kind: str, zoom_start: float, zoom_end: float) -> None:
    z, _, _ = render.motion_exprs(kind, frames=11)
    last = 10
    assert eval(z.replace("on", "0")) == pytest.approx(zoom_start)  # noqa: S307
    assert eval(z.replace("on", str(last))) == pytest.approx(zoom_end)  # noqa: S307


def test_unknown_motion_rejected() -> None:
    with pytest.raises(ValueError, match="unknown motion"):
        render.motion_exprs("spin")


def test_video_graph_has_three_scenes_and_two_transitions() -> None:
    graph = render.video_graph(1280, 720)
    assert graph.count("zoompan=") == 3
    assert "xfade=transition=fade" in graph
    assert "xfade=transition=slideleft" in graph
    assert "s=1280x720" in graph
    assert "scale=2560:1440" in graph  # 2x source for smooth motion
    assert graph.endswith("[vout]")


def test_audio_graph_ducks_and_limits() -> None:
    graph = render.audio_graph(3, 4)
    assert "[mus][nsc]sidechaincompress" in graph
    assert graph.endswith("alimiter=limit=0.794:level=false,atrim=end=30.000[aout]")
    # Padded past the end so the end-of-stream flush can't vary between runs.
    assert graph.count("apad=whole_dur=31.000") == 2
    stem = render.audio_graph(0, 1, stem_only=True)
    assert "amix" not in stem
    assert stem.endswith("[duck]atrim=end=30.000[aout]")


def test_build_command_x264() -> None:
    spec = render.RenderSpec("t", 1920, 1080, "libx264", preset="veryfast")
    cmd = render.build_command(spec, ["a.png", "b.png", "c.png"], "n.wav", "m.wav", Path("o.mp4"))
    joined = " ".join(cmd)
    assert cmd[0] == "ffmpeg"
    assert "-c:v libx264 -preset veryfast -crf 23" in joined
    assert "-c:a aac -b:a 192k -ar 48000 -ac 2" in joined
    assert "-t 30.000" in joined
    assert "+faststart" in joined
    assert cmd[-1] == "o.mp4"


def test_build_command_videotoolbox_uses_bitrate() -> None:
    spec = render.RenderSpec("t", 1280, 720, "h264_videotoolbox", bitrate="4M")
    cmd = render.build_command(spec, ["a", "b", "c"], "n", "m", Path("o.mp4"))
    assert "-b:v" in cmd
    assert "-crf" not in cmd


def test_build_command_requires_three_images() -> None:
    spec = render.RenderSpec("t", 1280, 720, "libx264")
    with pytest.raises(ValueError, match="expected 3 images"):
        render.build_command(spec, ["a"], "n", "m", Path("o.mp4"))


def test_matrix() -> None:
    names = [s.name for s in render.default_matrix(include_videotoolbox=True)]
    assert len(names) == 6
    assert "1080p-videotoolbox" in names
    assert len(render.default_matrix(include_videotoolbox=False)) == 4
