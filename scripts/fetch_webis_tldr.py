#!/usr/bin/env python3
"""Download Webis-TLDR-17 and keep only dating and relationship posts.

Webis-TLDR-17 is about 3.85M Reddit posts and comments (2006-2016) that end in a
"TL;DR" summary. Posts from the subreddits in data/nsfw_subreddits.txt are kept only when they
mention nobody under 18. It ships as one 3.1 GB zip on Zenodo, licensed CC BY 4.0.
See data/README.md for the citation.

Usage:
    python scripts/fetch_webis_tldr.py                    # download, check, filter
    python scripts/fetch_webis_tldr.py --zip PATH         # use a zip you already have
    python scripts/fetch_webis_tldr.py --list-subreddits  # count every subreddit, filter nothing

Outputs (all under data/, all gitignored):
    data/raw/corpus-webis-tldr-17.zip          the original download
    data/processed/webis_dating.parquet        filtered posts
    data/processed/subreddit_counts.csv        posts kept per subreddit
    data/processed/webis_dating_sample.jsonl   random sample for a quick look (--sample)

The zip is read as a stream, so the 12+ GB JSON file inside it is never unpacked
to disk. The author field is dropped: the project doesn't need usernames.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
import sys
import time
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

from relationship_explorer.rules import mentions_minor

ZENODO_URL = "https://zenodo.org/records/1043504/files/corpus-webis-tldr-17.zip?download=1"
ZIP_NAME = "corpus-webis-tldr-17.zip"
ZIP_MD5 = "e2fb1d5026cdb895ea640bdb134d0398"

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
OUT_DIR = DATA_DIR / "processed"
SUBREDDITS_FILE = DATA_DIR / "subreddits.txt"
NSFW_FILE = DATA_DIR / "nsfw_subreddits.txt"

# Columns kept in the output, in order. "author" and "body"/"normalizedBody" are
# left out: content + summary together hold the post text.
COLUMNS = [
    "id",
    "subreddit",
    "subreddit_id",
    "is_submission",
    "title",
    "content",
    "summary",
    "content_len",
    "summary_len",
]

# Words that hint a subreddit is about dating, used by --list-subreddits.
HINT_WORDS = (
    "relationship", "dating", "date", "tinder", "okcupid", "bumble", "hinge",
    "love", "marriage", "married", "breakup", "single", "r4r", "foreveralone",
    "longdistance", "divorce", "crush", "girlfriend", "boyfriend",
)

BATCH_SIZE = 20_000


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


# --------------------------------------------------------------------------- download


def md5_of(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download(dest: Path) -> None:
    """Download the zip to dest, resuming a partial file if one is there."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    have = part.stat().st_size if part.exists() else 0

    req = urllib.request.Request(ZENODO_URL, headers={"User-Agent": "relationship-explorer"})
    if have:
        req.add_header("Range", f"bytes={have}-")
        log(f"Resuming download at {have / 1e9:.2f} GB")
    else:
        log(f"Downloading {ZENODO_URL} (about 3.1 GB)")

    with urllib.request.urlopen(req, timeout=60) as resp:
        if have and resp.status != 206:  # server ignored the Range header
            have = 0
        total = have + int(resp.headers.get("Content-Length", 0))
        mode = "ab" if have else "wb"
        done, last = have, 0.0
        with part.open(mode) as f:
            for chunk in iter(lambda: resp.read(1024 * 1024), b""):
                f.write(chunk)
                done += len(chunk)
                now = time.monotonic()
                if now - last > 5:
                    pct = f" ({done / total:.0%})" if total else ""
                    log(f"  {done / 1e9:.2f} GB{pct}")
                    last = now
    part.rename(dest)


def ensure_zip(zip_arg: str | None, skip_md5: bool) -> Path:
    path = Path(zip_arg) if zip_arg else RAW_DIR / ZIP_NAME
    if not path.exists():
        if zip_arg:
            sys.exit(f"No file at {path}")
        download(path)
    if skip_md5:
        log("Skipping the md5 check")
    else:
        log("Checking md5 (takes a minute)")
        got = md5_of(path)
        if got != ZIP_MD5:
            sys.exit(
                f"md5 mismatch for {path}: got {got}, expected {ZIP_MD5}. "
                "Delete the file and run again."
            )
        log("md5 OK")
    return path


# --------------------------------------------------------------------------- reading


def iter_posts(zip_path: Path, limit: int | None = None):
    """Yield one parsed post per JSON line, streamed straight from the zip."""
    with zipfile.ZipFile(zip_path) as zf:
        members = [m for m in zf.infolist() if not m.is_dir()]
        if not members:
            sys.exit(f"{zip_path} is empty")
        member = max(members, key=lambda m: m.file_size)  # the one big JSON file
        log(f"Reading {member.filename} ({member.file_size / 1e9:.1f} GB unpacked)")
        with zf.open(member) as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace")
            bad = 0
            for n, line in enumerate(text, 1):
                if limit and n > limit:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    bad += 1
                if n % 500_000 == 0:
                    log(f"  {n:,} lines read")
            if bad:
                log(f"Skipped {bad:,} lines that weren't valid JSON")


def load_subreddits(path: Path) -> dict[str, str]:
    """Map lowercase name -> name as written in the list."""
    wanted = {}
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            wanted[line.lower()] = line
    if not wanted:
        sys.exit(f"No subreddits listed in {path}")
    return wanted


def to_row(post: dict) -> dict:
    title = post.get("title") or None
    return {
        "id": post.get("id"),
        "subreddit": post.get("subreddit"),
        "subreddit_id": post.get("subreddit_id"),
        "is_submission": bool(title),
        "title": title,
        "content": post.get("content"),
        "summary": post.get("summary"),
        "content_len": post.get("content_len"),
        "summary_len": post.get("summary_len"),
    }


# --------------------------------------------------------------------------- commands


def list_subreddits(zip_path: Path, limit: int | None, top: int) -> None:
    counts: Counter[str] = Counter()
    for post in iter_posts(zip_path, limit):
        counts[post.get("subreddit") or ""] += 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "all_subreddit_counts.csv"
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["subreddit", "posts"])
        w.writerows(counts.most_common())

    print(f"{sum(counts.values()):,} posts in {len(counts):,} subreddits. Full list: {out}\n")
    print(f"Top {top}:")
    for name, n in counts.most_common(top):
        print(f"  {n:>9,}  {name}")
    print("\nSubreddits whose names hint at dating or relationships:")
    for name, n in counts.most_common():
        if any(word in name.lower() for word in HINT_WORDS):
            print(f"  {n:>9,}  {name}")


def filter_dating(zip_path: Path, limit: int | None, sample_size: int, seed: int) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    nsfw = load_subreddits(NSFW_FILE)
    wanted = load_subreddits(SUBREDDITS_FILE) | nsfw
    log(f"Keeping {len(wanted)} subreddits from {SUBREDDITS_FILE.relative_to(REPO_ROOT)}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "webis_dating.parquet"
    tmp_path = out_path.with_suffix(".parquet.part")

    schema = pa.schema([
        ("id", pa.string()),
        ("subreddit", pa.string()),
        ("subreddit_id", pa.string()),
        ("is_submission", pa.bool_()),
        ("title", pa.string()),
        ("content", pa.string()),
        ("summary", pa.string()),
        ("content_len", pa.int64()),
        ("summary_len", pa.int64()),
    ])

    kept: Counter[str] = Counter()
    submissions: Counter[str] = Counter()
    rng = random.Random(seed)
    sample: list[dict] = []  # reservoir sample
    seen_total = 0
    batch: list[dict] = []

    with pq.ParquetWriter(tmp_path, schema, compression="zstd") as writer:
        for post in iter_posts(zip_path, limit):
            seen_total += 1
            sub = (post.get("subreddit") or "").lower()
            if sub not in wanted:
                continue
            row = to_row(post)
            if sub in nsfw and mentions_minor("\n".join(row[k] or "" for k in ("title", "content", "summary"))):
                continue
            batch.append(row)
            kept[row["subreddit"]] += 1
            submissions[row["subreddit"]] += row["is_submission"]

            n = sum(kept.values())
            if sample_size:
                if len(sample) < sample_size:
                    sample.append(row)
                else:
                    j = rng.randrange(n)
                    if j < sample_size:
                        sample[j] = row

            if len(batch) >= BATCH_SIZE:
                writer.write_table(pa.Table.from_pylist(batch, schema=schema))
                batch = []
        if batch:
            writer.write_table(pa.Table.from_pylist(batch, schema=schema))
    tmp_path.rename(out_path)

    counts_path = OUT_DIR / "subreddit_counts.csv"
    with counts_path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["subreddit", "posts", "submissions", "comments"])
        for name, n in kept.most_common():
            w.writerow([name, n, submissions[name], n - submissions[name]])

    total = sum(kept.values())
    print(f"Read {seen_total:,} posts, kept {total:,} from {len(kept)} subreddits.")
    for name, n in kept.most_common():
        print(f"  {n:>9,}  {name}")
    missing = sorted(set(wanted) - {s.lower() for s in kept})
    if missing:
        print("Not found in the data: " + ", ".join(wanted[m] for m in missing))
    print(f"\nWrote {out_path} ({out_path.stat().st_size / 1e6:.1f} MB) and {counts_path}")

    if sample_size and sample:
        sample_path = OUT_DIR / "webis_dating_sample.jsonl"
        sample.sort(key=lambda r: (r["subreddit"] or "", r["id"] or ""))
        with sample_path.open("w") as f:
            for row in sample:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"Wrote {len(sample)} random posts to {sample_path}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--zip", help="path to a corpus-webis-tldr-17.zip you already downloaded")
    p.add_argument("--skip-md5", action="store_true", help="don't check the zip's md5")
    p.add_argument("--list-subreddits", action="store_true", help="count posts per subreddit and stop")
    p.add_argument("--top", type=int, default=50, help="how many subreddits --list-subreddits prints")
    p.add_argument("--sample", type=int, default=1000, help="random posts to write to a JSONL sample (0 for none)")
    p.add_argument("--seed", type=int, default=17, help="random seed for the sample")
    p.add_argument("--limit", type=int, help="read only the first N lines (for quick tests)")
    args = p.parse_args()

    zip_path = ensure_zip(args.zip, args.skip_md5)
    if args.list_subreddits:
        list_subreddits(zip_path, args.limit, args.top)
    else:
        filter_dating(zip_path, args.limit, args.sample, args.seed)


if __name__ == "__main__":
    main()
