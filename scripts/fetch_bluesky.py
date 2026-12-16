#!/usr/bin/env python3
"""Search Bluesky for each keyword in data/keywords.txt and save the posts.

Search results lean hard toward recent weeks, so each keyword is searched once
per half-year from July 2023 (when Bluesky started growing) to today, taking
--per-window top posts from each. Dropped before saving: posts Bluesky's
moderation labels as adult or graphic, and posts by authors who asked Bluesky
to hide their posts from logged-out viewers (the app would show them publicly).

Writes data/raw/bluesky/<keyword>.jsonl, one file per keyword. A keyword whose
file exists is skipped, so a rerun picks up where it stopped. Only the
author's DID is kept (it is part of the post link); handles, names and avatars
are removed before saving. Signs in with BLUESKY_HANDLE and
BLUESKY_APP_PASSWORD from .env.

Usage:
    uv run python scripts/fetch_bluesky.py
    uv run python scripts/fetch_bluesky.py --per-window 80
"""

from __future__ import annotations

import argparse
import os
import re
from datetime import date, timedelta

from dotenv import load_dotenv

from relationship_explorer.bluesky import (
    Bluesky,
    half_years,
    is_adult,
    signed_in_only,
    strip_author,
)
from relationship_explorer.storage import (
    DATA_DIR,
    RAW_DIR,
    now_utc,
    read_list,
    write_jsonl,
)

OUT_DIR = RAW_DIR / "bluesky"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--per-window", type=int, default=50, help="top posts per keyword per half-year")
    args = p.parse_args()

    load_dotenv()
    bsky = Bluesky(os.environ["BLUESKY_HANDLE"], os.environ["BLUESKY_APP_PASSWORD"])
    windows = half_years(date(2023, 7, 1), date.today() + timedelta(days=1))

    seen: set[str] = set()
    adult = hidden = 0
    for keyword in read_list(DATA_DIR / "keywords.txt"):
        out = OUT_DIR / f"{re.sub(r'[^a-z0-9]+', '-', keyword.lower()).strip('-')}.jsonl"
        if out.exists():
            print(f"{keyword:24} already fetched")
            continue
        posts = []
        for since, until in windows:
            found = list(bsky.search(keyword, args.per_window, since=since.isoformat(), until=until.isoformat()))
            adult += sum(map(is_adult, found))
            hidden += sum(map(signed_in_only, found))
            posts += [post for post in found if not (is_adult(post) or signed_in_only(post))]
        new = sum(post["uri"] not in seen for post in posts)
        seen.update(post["uri"] for post in posts)
        write_jsonl(out, ({"fetched_at": now_utc(), "query": keyword, "data": strip_author(p)} for p in posts))
        print(f"{keyword:24} {len(posts):4} posts ({new} not seen under an earlier keyword)")

    print(f"\n{len(seen)} unique posts this run. Dropped: {adult} labeled adult, "
          f"{hidden} from authors who hide their posts from logged-out viewers.")


if __name__ == "__main__":
    main()
