#!/usr/bin/env python3
"""Draw the extraction eval set: 150 YouTube and Bluesky posts, 50 to tune the prompt on, 100 to score it.

Writes evals/extraction/sample.jsonl: each post's key (a hash of its post_id, so no
Bluesky DIDs reach the repo), platform and split. The draw is seeded. The file is
never overwritten, because the labels refer to it.

Usage:
    uv run python scripts/sample_extraction_set.py
"""

from __future__ import annotations

import sys
from collections import Counter

import duckdb

from relationship_explorer.build import DB_PATH
from relationship_explorer.extraction_eval import SAMPLE_PATH, sample
from relationship_explorer.storage import write_jsonl


def main() -> None:
    if SAMPLE_PATH.exists():
        sys.exit(f"{SAMPLE_PATH} already exists; the labels refer to it, so it isn't redrawn.")
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        rows = sample(con)
    write_jsonl(SAMPLE_PATH, rows)
    print(f"{SAMPLE_PATH}: {len(rows)} posts")
    for (platform, split), n in sorted(Counter((r["platform"], r["split"]) for r in rows).items()):
        print(f"  {platform:8} {split:5} {n:>3}")


if __name__ == "__main__":
    main()
