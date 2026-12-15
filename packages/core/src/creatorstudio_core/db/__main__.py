"""Database commands.

python -m creatorstudio_core.db upgrade   apply all migrations
python -m creatorstudio_core.db current   show the current revision
python -m creatorstudio_core.db check     exit 1 if migrations are pending
"""

import argparse
import sys

from creatorstudio_core.config import get_settings
from creatorstudio_core.db import migrate
from creatorstudio_core.db.engine import engine_from_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m creatorstudio_core.db")
    parser.add_argument("command", choices=["upgrade", "current", "check"])
    args = parser.parse_args(argv)
    engine = engine_from_settings(get_settings())
    try:
        if args.command == "upgrade":
            migrate.upgrade(engine)
            print(f"Database at {migrate.current_revision(engine)}")
        elif args.command == "current":
            print(migrate.current_revision(engine) or "empty")
        else:
            try:
                migrate.ensure_up_to_date(engine)
            except migrate.DatabaseNotReadyError as exc:
                print(exc, file=sys.stderr)
                return 1
            print("Database is up to date")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
