"""Run the API server: ``python -m creatorstudio_api``."""

import uvicorn

from creatorstudio_core.config import get_settings
from creatorstudio_core.structured_logging import configure_logging


def main() -> None:
    settings = get_settings()
    configure_logging("api", settings.log_level)
    uvicorn.run(
        "creatorstudio_api.main:create_app",
        factory=True,
        host=settings.api_host,
        port=settings.api_port,
        log_config=None,  # keep our JSON logging
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
