#!/usr/bin/env python3
"""Write a shortlist of candidate YouTube videos for you to pick from.

Pulls the latest uploads of each reaction channel in data/youtube_channels.txt
and the top results for each query in data/youtube_queries.txt, keeps videos
between --min-minutes and --max-minutes long, and writes data/videos.csv.

Put an x in the keep column of the 30 to 50 videos you want (at least 12 from
the reaction channels, so 10 can be hand-labeled), then run fetch_youtube.py.

Usage:
    uv run python scripts/shortlist_videos.py
    uv run python scripts/shortlist_videos.py --per-channel 20 --per-query 12 --force

Costs about 100 quota units per query plus a few units per channel (10,000 a day free).
"""

from __future__ import annotations

import argparse
import csv
import os
import sys

from dotenv import load_dotenv

from relationship_explorer.storage import DATA_DIR, read_list
from relationship_explorer.youtube import YouTube, parse_duration, video_url

OUT = DATA_DIR / "videos.csv"
FIELDS = ["keep", "kind", "channel", "title", "minutes", "views", "comments",
          "published", "video_id", "url", "found_by"]


def row(raw: dict, kind: str, found_by: str) -> dict:
    stats = raw.get("statistics", {})
    return {
        "keep": "",
        "kind": kind,
        "channel": raw["snippet"]["channelTitle"],
        "title": raw["snippet"]["title"],
        "minutes": round(parse_duration(raw["contentDetails"]["duration"]) / 60, 1),
        "views": int(stats.get("viewCount", 0)),
        "comments": int(stats.get("commentCount", 0)),  # 0 when comments are off
        "published": raw["snippet"]["publishedAt"][:10],
        "video_id": raw["id"],
        "url": video_url(raw["id"]),
        "found_by": found_by,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--per-channel", type=int, default=15, help="latest videos to keep per reaction channel")
    p.add_argument("--per-query", type=int, default=10, help="top results to keep per search query")
    p.add_argument("--min-minutes", type=float, default=2)
    p.add_argument("--max-minutes", type=float, default=30)
    p.add_argument("--force", action="store_true", help=f"overwrite {OUT.name}, losing any keep marks")
    args = p.parse_args()

    if OUT.exists() and not args.force:
        sys.exit(f"{OUT} already exists and may hold your keep marks. Use --force to overwrite it.")

    load_dotenv()
    yt = YouTube(os.environ["YOUTUBE_API_KEY"])

    def fits(raw: dict) -> bool:
        minutes = parse_duration(raw["contentDetails"]["duration"]) / 60
        return args.min_minutes <= minutes <= args.max_minutes

    rows: list[dict] = []
    seen: set[str] = set()

    for handle in read_list(DATA_DIR / "youtube_channels.txt"):
        channel = yt.channel(handle)
        uploads = channel["contentDetails"]["relatedPlaylists"]["uploads"]
        # Look at 4x as many uploads as needed: Shorts and long streams get filtered out.
        raws = [r for r in yt.videos(yt.upload_ids(uploads, args.per_channel * 4)) if fits(r)]
        kept = [r for r in raws if r["id"] not in seen][: args.per_channel]
        seen.update(r["id"] for r in kept)
        rows += [row(r, "reaction", handle) for r in kept]
        print(f"{handle:24} {len(kept):3} videos  ({channel['snippet']['title']})")

    for query in read_list(DATA_DIR / "youtube_queries.txt"):
        raws = [r for r in yt.videos(yt.search_ids(query)) if fits(r) and r["id"] not in seen]
        kept = raws[: args.per_query]
        seen.update(r["id"] for r in kept)
        rows += [row(r, "search", query) for r in kept]
        print(f"{query[:40]:40} {len(kept):3} videos")

    with OUT.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    reaction = sum(r["kind"] == "reaction" for r in rows)
    hours = sum(r["minutes"] for r in rows) / 60
    print(f"\n{len(rows)} candidates ({reaction} reaction, {len(rows) - reaction} search), "
          f"{hours:.1f} hours in all. Quota used: {yt.units} units.")
    print(f"Wrote {OUT}. Mark keep=x on 30 to 50 (12+ reaction, about 12 hours).")


if __name__ == "__main__":
    main()
