#!/usr/bin/env python3
"""Pull titles, descriptions and top-level comments for the videos you kept.

Reads the rows of data/videos.csv with something in the keep column and writes:
    data/raw/youtube/videos.jsonl              one record per video (rewritten each run)
    data/raw/youtube/comments/<video_id>.jsonl top-level comments, most relevant first

A video whose comment file exists is skipped, so a rerun picks up where it
stopped. Commenter names, avatars and channels are removed before saving.

Usage:
    uv run python scripts/fetch_youtube.py
    uv run python scripts/fetch_youtube.py --max-comments 500
"""

from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv

from relationship_explorer.storage import RAW_DIR, kept_videos, now_utc, write_jsonl
from relationship_explorer.youtube import YouTube, YouTubeError, strip_author

OUT_DIR = RAW_DIR / "youtube"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--max-comments", type=int, default=300, help="top-level comments per video")
    args = p.parse_args()

    picks = kept_videos()
    if not picks:
        sys.exit("No video in data/videos.csv has a keep mark yet.")
    kind = {row["video_id"]: row["kind"] for row in picks}

    load_dotenv()
    yt = YouTube(os.environ["YOUTUBE_API_KEY"])

    fetched_at = now_utc()
    raws = yt.videos(list(kind))
    write_jsonl(OUT_DIR / "videos.jsonl", ({"fetched_at": fetched_at, "kind": kind[r["id"]], "data": r} for r in raws))
    missing = set(kind) - {r["id"] for r in raws}
    if missing:
        print(f"Gone or private, skipped: {', '.join(sorted(missing))}")

    total = 0
    for raw in raws:
        video_id, title = raw["id"], raw["snippet"]["title"][:60]
        out = OUT_DIR / "comments" / f"{video_id}.jsonl"
        if out.exists():
            print(f"{video_id}  already fetched   {title}")
            continue
        try:
            threads = list(yt.comment_threads(video_id, args.max_comments))
        except YouTubeError as err:
            if err.reason != "commentsDisabled":
                raise
            threads = []  # an empty file records that there is nothing to fetch
        n = write_jsonl(out, ({"fetched_at": now_utc(), "data": strip_author(t)} for t in threads))
        total += n
        print(f"{video_id}  {n:4} comments   {title}")

    print(f"\n{len(raws)} videos, {total} new comments. Quota used: {yt.units} units.")


if __name__ == "__main__":
    main()
