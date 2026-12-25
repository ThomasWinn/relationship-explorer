#!/usr/bin/env python3
"""Build the public page's database from the full one, leaving out every post's text.

Reads data/processed/explorer.duckdb and writes data/processed/live.duckdb. The quotes stay in it, so
it goes to private storage, never into this repo. Safe to rerun at any time.

Usage:
    uv run python scripts/build_live_db.py
"""

from relationship_explorer.build import DB_PATH
from relationship_explorer.live import LIVE_DB_PATH, build_live


def main() -> None:
    build_live(DB_PATH, LIVE_DB_PATH, {})
    print(f"{LIVE_DB_PATH}: {LIVE_DB_PATH.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
