"""Command line: ``python -m creatorstudio_providers check``."""

import argparse
import logging

from creatorstudio_core.config import get_settings
from creatorstudio_core.db.engine import engine_from_settings
from creatorstudio_core.db.migrate import DatabaseNotReadyError, ensure_up_to_date
from creatorstudio_providers.check import run_checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m creatorstudio_providers")
    parser.add_argument("command", choices=["check"])
    parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)  # keep the output to the check lines
    settings = get_settings()
    engine = engine_from_settings(settings)
    try:
        ensure_up_to_date(engine)
    except DatabaseNotReadyError as exc:
        print(exc)
        return 1
    print("Provider check:")
    try:
        return run_checks(settings, engine)
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
