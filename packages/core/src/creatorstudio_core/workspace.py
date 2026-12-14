"""Layout and checks for the persistent local workspace.

Generated media and runtime state live in the workspace, never in the source
tree. The workspace is a host folder mounted into the containers.
"""

import tempfile
from pathlib import Path

WORKSPACE_SUBDIRS: tuple[str, ...] = (
    "projects",
    "assets",
    "exports",
    "cache",
    "db",
    "logs",
    ".runtime",
)


def runtime_dir(root: Path) -> Path:
    """Directory for process runtime state such as heartbeats."""
    return root / ".runtime"


def ensure_workspace(root: Path) -> None:
    """Create the workspace layout if it does not exist yet."""
    for name in WORKSPACE_SUBDIRS:
        (root / name).mkdir(parents=True, exist_ok=True)


def is_workspace_writable(root: Path) -> bool:
    """Return True if a file can be created and removed in the workspace."""
    try:
        with tempfile.NamedTemporaryFile(dir=runtime_dir(root), prefix=".probe-"):
            pass
    except OSError:
        return False
    return True
