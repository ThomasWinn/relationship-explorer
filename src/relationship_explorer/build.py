"""Build the DuckDB tables from the files the fetchers, extractor and embedder saved.

Every table is dropped and rebuilt from scratch on each run, so the tables
always match the files: posts and videos from data/raw/, preferences from the
full extraction runs in data/processed/extractions/, claim_about from the full
tagging runs in data/processed/about/, and post_embeddings from
data/processed/embeddings/. post_id is derived from each platform's own id, so
a preference still points at its post after a rebuild. speed_dates and couples
come from the speed dating and HCMST files in data/raw/. Transcripts go to a
separate private DB file.
"""

import json
import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pandas as pd
from pydantic import ValidationError

from relationship_explorer import bluesky, hcmst, reddit, speed_dating, youtube
from relationship_explorer.db import (
    EMBEDDING_DIM,
    TRANSCRIPT_SEGMENTS_DDL,
    create_tables,
    insert_rows,
)
from relationship_explorer.schema import Post, Preference
from relationship_explorer.storage import (
    PRIVATE_DIR,
    PROCESSED_DIR,
    RAW_DIR,
    read_jsonl,
)

DB_PATH = PROCESSED_DIR / "explorer.duckdb"
WEBIS_PATH = PROCESSED_DIR / "webis_dating.parquet"
TRANSCRIPTS_DIR = PRIVATE_DIR / "transcripts"
PRIVATE_DB_PATH = PRIVATE_DIR / "transcripts.duckdb"
EXTRACTIONS_DIR = PROCESSED_DIR / "extractions"
ABOUT_DIR = PROCESSED_DIR / "about"
EMBEDDINGS_DIR = PROCESSED_DIR / "embeddings"
SPEED_DATING_PATH = RAW_DIR / "speed_dating" / "Speed Dating Data.csv"
HCMST_PATH = RAW_DIR / "hcmst" / "HCMST 2017 to 2022 small public version 2.2.dta"

# Reddit posts: title, the post text, and the author's own TL;DR, as one text.
# Only submissions (t3_ ids) get a link; a comment's needs its thread id, which Webis lacks.
WEBIS_INSERT = """
INSERT INTO posts
SELECT 'reddit:' || id, 'reddit', NULL, subreddit, url, text, NULL, ?::TIMESTAMPTZ
FROM (
    SELECT id, subreddit,
           CASE WHEN starts_with(id, 't3_')
                THEN 'https://www.reddit.com/r/' || subreddit || '/comments/' || substr(id, 4) || '/'
           END AS url,
           trim(concat_ws(chr(10) || chr(10), title, content, 'TL;DR: ' || summary)) AS text
    FROM read_parquet(?)
    QUALIFY row_number() OVER (PARTITION BY id) = 1
)
WHERE text <> ''
"""

# The same Reddit text under two ids (reposted, or posted to two subreddits) is
# one person's post: keep the earliest copy (Webis rows have no date, so they win).
REDDIT_DEDUPE = """
DELETE FROM posts WHERE post_id IN (
    SELECT post_id FROM posts WHERE platform = 'reddit'
    QUALIFY row_number() OVER (PARTITION BY text ORDER BY posted_at NULLS FIRST, post_id) > 1
)
"""


def _youtube(raw_dir: Path, skipped: Counter) -> tuple[list, list[Post]]:
    videos_path = raw_dir / "youtube" / "videos.jsonl"
    if not videos_path.exists():
        return [], []
    videos = [youtube.to_video(r["data"], r["kind"], r["fetched_at"]) for r in read_jsonl(videos_path)]
    channel = {v.video_id: v.channel for v in videos}
    posts = []
    for path in sorted((raw_dir / "youtube" / "comments").glob("*.jsonl")):
        if path.stem not in channel:  # a video dropped from the picks since its comments were fetched
            continue
        for record in read_jsonl(path):
            post = youtube.to_post(record["data"], channel[path.stem], record["fetched_at"])
            if post:
                posts.append(post)
            else:
                skipped["youtube"] += 1
    return videos, posts


def _bluesky(raw_dir: Path, skipped: Counter) -> list[Post]:
    posts = {}
    for path in sorted((raw_dir / "bluesky").glob("*.jsonl")):
        for record in read_jsonl(path):
            try:
                post = bluesky.to_post(record["data"], record["fetched_at"])
            except ValidationError:  # e.g. a client that wrote a malformed createdAt
                post = None
            if post:
                posts.setdefault(post.post_id, post)
            else:
                skipped["bluesky"] += 1
    return list(posts.values())


def _reddit(raw_dir: Path, skipped: Counter) -> list[Post]:
    """Recent posts from Arctic Shift; the older Webis posts are loaded separately."""
    posts = {}
    for path in sorted((raw_dir / "reddit").glob("*/*.jsonl")):
        for record in read_jsonl(path):
            post = reddit.to_post(record["data"], record["fetched_at"])
            if post:
                posts.setdefault(post.post_id, post)
            else:
                skipped["reddit"] += 1
    return list(posts.values())


def _transcripts(transcripts_dir: Path, private_db_path: Path) -> int:
    rows = []
    for path in sorted(transcripts_dir.glob("*/*.json")):
        t = json.loads(path.read_text())
        rows += [
            [t["video_id"], t["model"], i, s["start_s"], s["end_s"], s["role"], s["speaker"], s["text"]]
            for i, s in enumerate(t["segments"])
        ]
    private_db_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(private_db_path)) as con:
        con.execute("DROP TABLE IF EXISTS transcript_segments")
        con.execute(TRANSCRIPT_SEGMENTS_DDL)
        if rows:
            con.executemany("INSERT INTO transcript_segments VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    return len(rows)


def _preferences(con: duckdb.DuckDBPyConnection, extractions_dir: Path) -> tuple[int, int]:
    """Load full runs (<model>/<prompt_version>/all/ and /reddit/); runs on the labeled samples are only scored.

    Returns (loaded, unlinked): a preference whose post is no longer collected has no link, so it's left out.
    """
    records = {}
    for path in sorted(p for s in ("all", "reddit") for p in extractions_dir.glob(f"*/*/{s}/batch-*.jsonl")):
        for r in read_jsonl(path):
            records[(r["post_id"], r["model"], r["prompt_version"])] = r  # a rerun replaces, never doubles
    if not records:
        return 0, 0
    post_ids = sorted({post_id for post_id, _, _ in records})
    urls = dict(con.execute(
        "SELECT post_id, url FROM posts WHERE url IS NOT NULL AND post_id IN (SELECT unnest(?::VARCHAR[]))",
        [post_ids],
    ).fetchall())
    prefs, unlinked = [], 0
    for r in records.values():
        url = urls.get(r["post_id"])
        for p in r["preferences"]:
            if url is None:
                unlinked += 1
                continue
            prefs.append(Preference(**p, post_id=r["post_id"], model=r["model"],
                                    prompt_version=r["prompt_version"], source_url=url))
    return insert_rows(con, "preferences", prefs), unlinked


def _about(con: duckdb.DuckDBPyConnection, about_dir: Path) -> int:
    """Load who each claim is about from full tagging runs. A claim tagged twice keeps its newest tag."""
    records = [r for path in about_dir.glob("*/*/all/batch-*.jsonl") for r in read_jsonl(path)]
    tags = {r["claim_key"]: r for r in sorted(records, key=lambda r: r["tagged_at"])}
    if tags:
        con.executemany("INSERT INTO claim_about VALUES (?, ?, ?, ?)",
                        [[r["claim_key"], r["about"], r["model"], r["prompt_version"]] for r in tags.values()])
    return len(tags)


def _embeddings(con: duckdb.DuckDBPyConnection, embeddings_dir: Path) -> int:
    """Load <model>.parquet files of (post_id, embedding) for posts still collected."""
    loaded = 0
    for path in sorted(embeddings_dir.glob("*.parquet")):
        loaded += con.execute(
            f"INSERT INTO post_embeddings SELECT post_id, ?, embedding::FLOAT[{EMBEDDING_DIM}] "
            "FROM read_parquet(?) WHERE post_id IN (SELECT post_id FROM posts)",
            [path.stem, str(path)],
        ).fetchone()[0]
    return loaded


def _insert_frame(con: duckdb.DuckDBPyConnection, table: str, df: pd.DataFrame) -> int:
    """Insert a frame whose columns are named as the table's."""
    con.register("frame", df)
    try:
        con.execute(f"INSERT INTO {table} BY NAME SELECT * FROM frame")
    finally:
        con.unregister("frame")
    return len(df)


def build(
    raw_dir: Path = RAW_DIR,
    db_path: Path = DB_PATH,
    webis_path: Path = WEBIS_PATH,
    transcripts_dir: Path = TRANSCRIPTS_DIR,
    private_db_path: Path = PRIVATE_DB_PATH,
    extractions_dir: Path = EXTRACTIONS_DIR,
    embeddings_dir: Path = EMBEDDINGS_DIR,
    about_dir: Path = ABOUT_DIR,
    speed_dating_path: Path = SPEED_DATING_PATH,
    hcmst_path: Path = HCMST_PATH,
) -> dict:
    skipped: Counter = Counter()
    videos, youtube_posts = _youtube(raw_dir, skipped)
    bluesky_posts = _bluesky(raw_dir, skipped)
    reddit_posts = _reddit(raw_dir, skipped)

    db_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(db_path)) as con:
        for table in ("posts", "videos", "preferences", "claim_about", "post_embeddings", "speed_dates", "couples"):
            con.execute(f"DROP TABLE IF EXISTS {table}")
        create_tables(con)
        insert_rows(con, "videos", videos)
        insert_rows(con, "posts", youtube_posts + bluesky_posts + reddit_posts)
        if webis_path.exists():
            mtime = datetime.fromtimestamp(os.path.getmtime(webis_path), UTC).isoformat()
            con.execute(WEBIS_INSERT, [mtime, str(webis_path)])
        duplicates = con.execute(REDDIT_DEDUPE).fetchone()[0]
        preferences, unlinked = _preferences(con, extractions_dir)
        claims_tagged = _about(con, about_dir)
        embeddings = _embeddings(con, embeddings_dir)
        speed_dates = _insert_frame(con, "speed_dates", speed_dating.read(speed_dating_path)) \
            if speed_dating_path.exists() else 0
        couples = _insert_frame(con, "couples", hcmst.read(hcmst_path)) if hcmst_path.exists() else 0
        by_platform = dict(con.execute("SELECT platform, count(*) FROM posts GROUP BY platform").fetchall())

    return {
        "videos": len(videos),
        "posts": by_platform,
        "skipped": sum(skipped.values()),
        "duplicates": duplicates,
        "preferences": preferences,
        "preferences_unlinked": unlinked,
        "claims_tagged": claims_tagged,
        "embeddings": embeddings,
        "speed_dates": speed_dates,
        "couples": couples,
        "transcript_segments": _transcripts(transcripts_dir, private_db_path),
    }
