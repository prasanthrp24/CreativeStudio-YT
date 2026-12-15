from pathlib import Path

import pytest

from creatorstudio_worker.handlers.base import PermanentJobError
from creatorstudio_worker.handlers.render_sample import check_output, ffmpeg_args
from creatorstudio_worker.media import parse_progress_line


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("out_time_us=2500000\n", 0.5),
        ("out_time_ms=5000000", 1.0),
        ("out_time_us=9000000", 1.0),  # never above 1
        ("out_time_us=N/A", None),
        ("frame=10", None),
        ("progress=end", None),
    ],
)
def test_parse_progress_line(line: str, expected: float | None) -> None:
    assert parse_progress_line(line, 5.0) == expected


def _info(duration: str = "5.000000", vcodec: str = "h264", acodec: str = "aac") -> dict:
    return {
        "streams": [
            {"codec_type": "video", "codec_name": vcodec, "width": 1280, "height": 720},
            {"codec_type": "audio", "codec_name": acodec},
        ],
        "format": {"duration": duration},
    }


def test_check_output_accepts_valid_render() -> None:
    check_output(_info(), 5.0)


@pytest.mark.parametrize(
    ("info", "problem"),
    [
        (_info(vcodec="hevc"), "video"),
        (_info(acodec="mp3"), "audio"),
        (_info(duration="4.5"), "duration"),
        ({"format": {}}, "no streams"),
    ],
)
def test_check_output_rejects_bad_render(info: dict, problem: str) -> None:
    with pytest.raises(PermanentJobError, match=problem):
        check_output(info, 5.0)


def test_ffmpeg_args_are_a_safe_list() -> None:
    args = ffmpeg_args(2.0, Path("/w/out.mp4"))
    assert args[-1] == "/w/out.mp4"
    assert "testsrc2=size=1280x720:rate=30:duration=2.000" in args
    assert args[args.index("-c:v") + 1] == "libx264"
    assert all(isinstance(a, str) for a in args)
