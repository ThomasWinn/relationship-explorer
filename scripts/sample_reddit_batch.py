#!/usr/bin/env python3
"""Draw the Reddit batch: 750 posts a year from 2017 to 2026, 5 a year of them set aside to label by hand.

Writes evals/extraction/reddit_sample.jsonl: each post's key (a hash of its post_id),
year and split. The draw is seeded. The posts to label only score the model on Reddit,
so none comes from the pilot run, whose rows have been read. The file is never
overwritten, because the labels refer to it.

Usage:
    uv run python scripts/sample_reddit_batch.py
"""

from __future__ import annotations

import sys
from collections import Counter

import duckdb

from relationship_explorer.build import DB_PATH
from relationship_explorer.extraction_eval import (
    REDDIT_SAMPLE_PATH,
    post_key,
    reddit_sample,
)
from relationship_explorer.storage import PRIVATE_DIR, read_jsonl, write_jsonl

PILOT = PRIVATE_DIR / "reddit-pilot" / "run"


def main() -> None:
    if REDDIT_SAMPLE_PATH.exists():
        sys.exit(f"{REDDIT_SAMPLE_PATH} already exists; the labels refer to it, so it isn't redrawn.")
    seen = {post_key(r["post_id"]) for path in PILOT.glob("batch-*.jsonl") for r in read_jsonl(path)}
    if not seen:
        sys.exit(f"No pilot rows in {PILOT}: without them, a post already read could be set aside to label.")
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        rows = reddit_sample(con, seen=seen)
    write_jsonl(REDDIT_SAMPLE_PATH, rows)
    print(f"{REDDIT_SAMPLE_PATH}: {len(rows)} posts ({len(seen)} pilot posts kept out of the ones to label)")
    for (year, split), n in sorted(Counter((r["year"], r["split"]) for r in rows).items()):
        print(f"  {year} {split:13} {n:>4}")


if __name__ == "__main__":
    main()
