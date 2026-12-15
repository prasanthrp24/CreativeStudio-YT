import os
import subprocess
import time
from array import array
from pathlib import Path

import pytest

from benchmarks import system_info
from benchmarks.ai import parse_llama_bench, word_accuracy
from benchmarks.assets import Segment
from benchmarks.tools import Measurement, measured_run, parse_time_output
from benchmarks.validate import check_streams, ducking_windows, parse_ebur128, rms_db

MAC_TIME = """
       12.50 real        20.10 user         0.90 sys
           157286400  maximum resident set size
                   0  average shared memory size
"""

GNU_TIME = """
\tCommand being timed: "ffmpeg ..."
\tUser time (seconds): 20.10
\tSystem time (seconds): 0.90
\tMaximum resident set size (kbytes): 153600
"""


@pytest.mark.parametrize("text", [MAC_TIME, GNU_TIME])
def test_parse_time_output(text: str) -> None:
    m = parse_time_output(text, wall_seconds=10.5)
    assert m.user_seconds == 20.1
    assert m.sys_seconds == 0.9
    assert m.max_rss_bytes == 157_286_400
    assert m.cpu_percent() == pytest.approx(200.0)
    data = m.to_dict(logical_cpus=4)
    assert data["cpu_percent_of_machine"] == 50.0
    assert data["max_rss_mb"] == 150.0


def test_parse_time_output_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        parse_time_output("nothing here", 1.0)


def test_zero_wall_time_is_safe() -> None:
    assert Measurement(0, 1, 1, 0).cpu_percent() == 0.0


def _probe(**overrides: object) -> dict[str, object]:
    video = {"codec_type": "video", "codec_name": "h264", "width": 1280, "height": 720,
             "avg_frame_rate": "30/1", "pix_fmt": "yuv420p"}  # fmt: skip
    audio = {"codec_type": "audio", "codec_name": "aac", "sample_rate": "48000", "channels": 2}
    video.update(overrides)
    return {"streams": [video, audio], "format": {"duration": "30.016"}}


def test_check_streams_all_pass() -> None:
    checks = check_streams(_probe(), 1280, 720)
    assert all(c.passed for c in checks), [c for c in checks if not c.passed]
    assert len(checks) == 7


def test_check_streams_detects_wrong_resolution_and_fps() -> None:
    failed = {c.name for c in check_streams(_probe(width=1920, avg_frame_rate="25/1"), 1280, 720)}
    failed_names = {n for n in failed if not next(c for c in check_streams(
        _probe(width=1920, avg_frame_rate="25/1"), 1280, 720) if c.name == n).passed}  # fmt: skip
    assert failed_names == {"resolution is 1280x720", "frame rate is 30 fps"}


def test_check_streams_video_only() -> None:
    assert len(check_streams(_probe(), 1280, 720, expect_audio=False)) == 5


def test_rms_db() -> None:
    full_scale = array("h", [32767, -32767] * 24_000)  # 1 s square wave
    assert rms_db(full_scale, 0, 1) == pytest.approx(0.0, abs=0.01)
    assert rms_db(array("h", [0] * 48_000), 0, 1) == float("-inf")


def test_ducking_windows_skip_attack_release_and_short_gaps() -> None:
    segments = [Segment(1.0, 5.0, "a"), Segment(11.0, 16.0, "b"), Segment(21.0, 27.6, "c")]
    speech, gaps = ducking_windows(segments)
    assert speech == [(1.3, 4.9), (11.3, 15.9), (21.3, 27.5)]
    assert gaps == [(6.0, 10.9), (17.0, 20.9)]  # last gap (28.6 to 28.0) is too short


EBUR128 = """
[Parsed_ebur128_0 @ 0x1] Summary:

  Integrated loudness:
    I:         -16.4 LUFS
    Threshold: -26.6 LUFS

  True peak:
    Peak:       -2.3 dBFS
"""


def test_parse_ebur128() -> None:
    assert parse_ebur128(EBUR128) == (-16.4, -2.3)
    with pytest.raises(ValueError):
        parse_ebur128("no summary")


def test_word_accuracy() -> None:
    ref = "Scene two pans slowly across the image."
    assert word_accuracy(ref, "scene two pans slowly across the image") == 1.0
    assert word_accuracy(ref, "scene 2 pans across image") == pytest.approx(4 / 7, abs=0.001)
    assert word_accuracy("", "anything") == 0.0


def test_word_accuracy_normalised_ignores_formatting() -> None:
    ref = "Welcome to the CreatorStudio benchmark. This is scene one."
    hyp = "Welcome to the creator studio benchmark, this is scene 1."
    assert word_accuracy(ref, hyp) == pytest.approx(7 / 9, abs=0.001)
    assert word_accuracy(ref, hyp, normalise=True) == 1.0
    # A real recognition error still counts.
    assert word_accuracy(ref, "welcome to the creator benchmark this is scene 1", True) < 1.0


def test_parse_llama_bench() -> None:
    stdout = (
        '[{"n_prompt": 128, "n_gen": 0, "avg_ts": 85.123},'
        ' {"n_prompt": 0, "n_gen": 64, "avg_ts": 21.5}]'
    )
    assert parse_llama_bench(stdout) == {
        "prompt_tokens_per_s": 85.12,
        "generation_tokens_per_s": 21.5,
    }


def test_measured_run_timeout_stops_child_processes(tmp_path: Path) -> None:
    pid_file = tmp_path / "child.pid"
    script = f"sleep 30 & echo $! > {pid_file}; wait"
    with pytest.raises(subprocess.TimeoutExpired):
        measured_run(["sh", "-c", script], tmp_path / "log.txt", timeout=1)
    child = int(pid_file.read_text())
    time.sleep(0.2)
    with pytest.raises(ProcessLookupError):
        os.kill(child, 0)
    assert "timed out" in (tmp_path / "log.txt").read_text()


def test_parse_host_state_outputs() -> None:
    swap = "vm.swapusage: total = 8192.00M  used = 7498.25M  free = 693.75M  (encrypted)"
    assert system_info.parse_swapusage(swap) == 7498.25
    therm = "CPU Power notify\n\tCPU_Scheduler_Limit \t= 100\n\tCPU_Speed_Limit \t= 41\n"
    assert system_info.parse_cpu_speed_limit(therm) == 41
    assert system_info.parse_cpu_speed_limit("No thermal warning") is None


def test_docker_info_without_daemon(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(system_info.shutil, "which", lambda _: "/usr/local/bin/docker")
    monkeypatch.setattr(
        system_info, "_cmd", lambda _: '{"NCPU": 0, "ServerErrors": ["Cannot connect"]}'
    )
    assert system_info.docker_info()["available"] is False
    monkeypatch.setattr(system_info, "_cmd", lambda _: '{"NCPU": 4, "MemTotal": 2147483648}')
    assert system_info.docker_info() == {
        "available": True,
        "ncpu": 4,
        "mem_total_bytes": 2147483648,
    }
