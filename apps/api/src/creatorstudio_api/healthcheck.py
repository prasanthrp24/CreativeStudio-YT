"""Container health probe: ``python -m creatorstudio_api.healthcheck``.

Exits 0 when GET /health returns 200, otherwise 1. Uses only the standard
library so the runtime image needs no curl.
"""

import sys
import urllib.request

from creatorstudio_core.config import get_settings


def main() -> int:
    port = get_settings().api_port
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3) as response:
            return 0 if response.status == 200 else 1
    except OSError:
        return 1


if __name__ == "__main__":
    sys.exit(main())
