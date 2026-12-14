import os
from pathlib import Path

import pytest

from creatorstudio_core.workspace import (
    WORKSPACE_SUBDIRS,
    ensure_workspace,
    is_workspace_writable,
)


def test_ensure_workspace_creates_layout_and_is_idempotent(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    ensure_workspace(root)
    (root / "projects" / "keep.txt").write_text("data")
    ensure_workspace(root)
    for name in WORKSPACE_SUBDIRS:
        assert (root / name).is_dir()
    assert (root / "projects" / "keep.txt").read_text() == "data"


def test_writable_workspace(tmp_path: Path) -> None:
    ensure_workspace(tmp_path)
    assert is_workspace_writable(tmp_path)
    assert list((tmp_path / ".runtime").iterdir()) == []  # probe file cleaned up


def test_missing_workspace_is_not_writable(tmp_path: Path) -> None:
    assert not is_workspace_writable(tmp_path / "does-not-exist")


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permissions")
def test_read_only_workspace_is_not_writable(tmp_path: Path) -> None:
    ensure_workspace(tmp_path)
    runtime = tmp_path / ".runtime"
    runtime.chmod(0o500)
    try:
        assert not is_workspace_writable(tmp_path)
    finally:
        runtime.chmod(0o700)
