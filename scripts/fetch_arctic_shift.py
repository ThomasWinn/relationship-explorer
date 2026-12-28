#!/usr/bin/env python3
"""Pull recent Reddit posts for each subreddit in data/arctic_subreddits.txt from Arctic Shift.

Webis-TLDR-17 stops in 2016. This samples 2017 onward evenly: the first 100
posts after the 1st and after the 15th of every month, per subreddit. Dropped
before saving: removed and deleted posts (their text is gone), NSFW posts and
moderator posts. Author fields are never requested.

With --nsfw it fetches only posts marked NSFW, into <subreddit>-nsfw/, and also reads
data/nsfw_subreddits.txt. A post that mentions anyone under 18 is never saved.

Writes data/raw/reddit/<subreddit>/<YYYY-MM>.jsonl, one file per month. A
month whose file exists is skipped, so a rerun picks up where it stopped; a
month that keeps failing is left unwritten and retried next run.

Usage:
    uv run python scripts/fetch_arctic_shift.py
    uv run python scripts/fetch_arctic_shift.py --start 2024-01-01 --subreddit dating
"""

from __future__ import annotations

import argparse
import time
from collections import defaultdict
from datetime import date

import httpx

from relationship_explorer.reddit import ArcticShift, half_months, is_kept
from relationship_explorer.storage import (
    DATA_DIR,
    RAW_DIR,
    now_utc,
    read_list,
    write_jsonl,
)

OUT_DIR = RAW_DIR / "reddit"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", type=date.fromisoformat, default=date(2017, 1, 1))
    p.add_argument("--subreddit", action="append", help="only these (default: data/arctic_subreddits.txt)")
    p.add_argument("--pause", type=float, default=1.0, help="seconds between requests")
    p.add_argument("--nsfw", action="store_true", help="only posts marked NSFW")
    args = p.parse_args()

    end = date.today().replace(day=1)  # whole months only
    arctic = ArcticShift()
    total_kept = total_seen = 0
    lists = ["arctic_subreddits.txt", *(["nsfw_subreddits.txt"] if args.nsfw else [])]
    for sub in args.subreddit or [name for file in lists for name in read_list(DATA_DIR / file)]:
        months: dict[str, list] = defaultdict(list)
        for after, before in half_months(args.start, end):
            months[after.strftime("%Y-%m")].append((after, before))
        sub_kept = 0
        for month, windows in months.items():
            out = OUT_DIR / (f"{sub}-nsfw" if args.nsfw else sub) / f"{month}.jsonl"
            if out.exists():
                continue
            try:
                found = []
                for after, before in windows:
                    found += arctic.posts(sub, after, before, nsfw=args.nsfw)
                    time.sleep(args.pause)
            except (httpx.HTTPError, ValueError, KeyError) as err:  # incl. a malformed answer
                print(f"r/{sub} {month}: failed, will retry next run ({err})")
                continue
            kept = [post for post in found if is_kept(post, args.nsfw)]
            write_jsonl(out, ({"fetched_at": now_utc(), "data": post} for post in kept))
            sub_kept += len(kept)
            total_kept += len(kept)
            total_seen += len(found)
            print(f"r/{sub:20} {month}  kept {len(kept):3} of {len(found):3}")
        print(f"r/{sub}: {sub_kept:,} posts kept this run\n")

    print(f"Done: kept {total_kept:,} of {total_seen:,} posts fetched this run.")


if __name__ == "__main__":
    main()
