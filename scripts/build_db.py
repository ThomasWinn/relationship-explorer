#!/usr/bin/env python3
"""Rebuild the posts and videos tables from the raw files, and the private transcript table.

Reads data/raw/ (YouTube and Bluesky), data/processed/webis_dating.parquet if it
exists, and data/private/transcripts/. Writes data/processed/explorer.duckdb
(posts, videos; preferences is left alone) and data/private/transcripts.duckdb.
Safe to rerun at any time.

Usage:
    uv run python scripts/build_db.py
"""

from __future__ import annotations

import duckdb

from relationship_explorer.build import DB_PATH, PRIVATE_DB_PATH, build


def main() -> None:
    counts = build()
    print(f"{DB_PATH}")
    print(f"  videos: {counts['videos']}")
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        rows = con.execute(
            "SELECT platform, coalesce(channel, '-'), count(*) FROM posts GROUP BY ALL ORDER BY 1, 3 DESC"
        ).fetchall()
    for platform, channel, n in rows:
        print(f"  {platform:8} {channel[:30]:30} {n:>8,}")
    print(f"  posts in all: {sum(counts['posts'].values()):,}  (skipped with no text: {counts['skipped']}, "
          f"Reddit duplicates dropped: {counts['duplicates']:,})")
    print(f"{PRIVATE_DB_PATH}\n  transcript segments: {counts['transcript_segments']:,}")


if __name__ == "__main__":
    main()
