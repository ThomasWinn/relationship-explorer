#!/usr/bin/env python3
"""Rebuild every table from the saved files, and the private transcript table.

Reads data/raw/ (YouTube, Bluesky, Reddit, speed dating, HCMST),
data/processed/webis_dating.parquet if it exists, the full extraction runs in
data/processed/extractions/, the embeddings in data/processed/embeddings/, and
data/private/transcripts/. Writes data/processed/explorer.duckdb (posts, videos,
preferences, post_embeddings, speed_dates, couples) and
data/private/transcripts.duckdb. Safe to rerun at any time.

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
    unlinked = f" ({counts['preferences_unlinked']} left out: post no longer collected)" \
        if counts["preferences_unlinked"] else ""
    print(f"  preferences: {counts['preferences']:,}{unlinked}")
    print(f"  claims tagged with who they're about: {counts['claims_tagged']:,}")
    print(f"  post embeddings: {counts['embeddings']:,}")
    print(f"  speed dates: {counts['speed_dates']:,}  (one row per person per date)")
    print(f"  couples: {counts['couples']:,}  (one row per person surveyed in 2017)")
    print(f"{PRIVATE_DB_PATH}\n  transcript segments: {counts['transcript_segments']:,}")


if __name__ == "__main__":
    main()
