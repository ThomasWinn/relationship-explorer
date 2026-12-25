import json

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from relationship_explorer import hcmst, speed_dating
from relationship_explorer.build import build
from relationship_explorer.db import EMBEDDING_DIM

FETCHED = "2026-12-15T09:00:00+00:00"
DID = "did:plc:abc"


def write(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records))


def video(video_id):
    return {
        "fetched_at": FETCHED, "kind": "reaction",
        "data": {
            "id": video_id,
            "snippet": {"publishedAt": "2025-01-01T00:00:00Z", "channelTitle": "Hec Speaks",
                        "title": "A video", "description": ""},
            "contentDetails": {"duration": "PT10M"},
        },
    }


def comment(comment_id, video_id, text="Height is overrated."):
    return {"fetched_at": FETCHED, "data": {"id": comment_id, "snippet": {"topLevelComment": {
        "id": comment_id,
        "snippet": {"videoId": video_id, "textDisplay": text, "publishedAt": "2025-02-01T00:00:00Z"},
    }}}}


def bsky(rkey, text="Dating apps are a chore."):
    uri = f"at://{DID}/app.bsky.feed.post/{rkey}"
    return {"fetched_at": FETCHED, "query": "dating", "data": {
        "uri": uri, "author": {"did": DID},
        "record": {"text": text, "createdAt": "2025-03-01T00:00:00.000Z"},
    }}


def arctic(post_id, title="Is 5'9 too short?"):
    return {"fetched_at": FETCHED, "data": {
        "id": post_id, "subreddit": "dating", "title": title, "selftext": "", "created_utc": 1749513600,
        "over_18": False, "distinguished": None, "score": 3, "num_comments": 4,
    }}


def make_raw(tmp_path):
    raw = tmp_path / "raw"
    write(raw / "youtube" / "videos.jsonl", [video("v1")])
    write(raw / "youtube" / "comments" / "v1.jsonl", [comment("c1", "v1"), comment("c2", "v1", text=" ")])
    # The same post found under two keywords is stored once.
    write(raw / "bluesky" / "dating.jsonl", [bsky("a"), bsky("b")])
    write(raw / "bluesky" / "first-date.jsonl", [bsky("b")])
    # A post on a window boundary can come back twice; it's stored once.
    write(raw / "reddit" / "dating" / "2025-06.jsonl", [arctic("1l7a"), arctic("1l7a")])
    return raw


def make_webis(tmp_path):
    path = tmp_path / "webis_dating.parquet"
    pq.write_table(pa.Table.from_pylist([
        {"id": "t3_abc12", "subreddit": "dating_advice", "is_submission": True, "title": "Too picky?",
         "content": "I only date tall men.", "summary": "Am I too picky"},
        # The same post under a second id (posted to two subreddits) is kept once.
        {"id": "t3_dup99", "subreddit": "relationship_advice", "is_submission": True, "title": "Too picky?",
         "content": "I only date tall men.", "summary": "Am I too picky"},
        {"id": "c0r2xyz", "subreddit": "relationships", "is_submission": False, "title": None,
         "content": "Talk to her.", "summary": None},
        {"id": "c0r2xyz", "subreddit": "relationships", "is_submission": False, "title": None,
         "content": "Talk to her.", "summary": None},
    ]), path)
    return path


def make_transcript(tmp_path):
    path = tmp_path / "private" / "transcripts" / "gemini-4-hydrogen" / "v1.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"video_id": "v1", "model": "gemini-4-hydrogen", "segments": [
        {"start_s": 0, "end_s": 30, "role": "creator", "speaker": "host", "text": "Welcome back."},
        {"start_s": 30, "end_s": 45, "role": "clip", "speaker": "woman", "text": "He has to be six foot."},
    ]}))
    return path.parent.parent


def extraction(post_id, preferences):
    return {"post_id": post_id, "model": "claude-haiku-5-5", "prompt_version": "v1",
            "extracted_at": FETCHED, "preferences": preferences}


TALL = {"topic": "height", "stance": "claims", "quote": "Height is overrated."}


def make_extractions(tmp_path):
    root = tmp_path / "extractions"
    write(root / "claude-haiku-5-5" / "v1" / "all" / "batch-0001.jsonl", [
        extraction("youtube:c1", [TALL]),
        extraction(f"bluesky:at://{DID}/app.bsky.feed.post/a", []),  # nothing stated
        extraction("youtube:gone", [TALL]),  # its post is no longer collected
    ])
    write(root / "claude-haiku-5-5" / "v1" / "reddit" / "batch-0001.jsonl", [
        extraction("reddit:t3_1l7a", [{**TALL, "quote": "Is 5'9 too short?"}])])
    # Runs on the labeled samples are for scoring, never loaded.
    for labeled in ("test", "reddit-labels"):
        write(root / "claude-haiku-5-5" / "v1" / labeled / "batch-0001.jsonl", [extraction("youtube:c1", [TALL, TALL])])
    return root


def make_embeddings(tmp_path):
    path = tmp_path / "embeddings" / "bge-small-en-v1.5.parquet"
    path.parent.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist([
        {"post_id": "youtube:c1", "embedding": [0.1] * EMBEDDING_DIM},
        {"post_id": "youtube:gone", "embedding": [0.2] * EMBEDDING_DIM},
    ]), path)
    return path.parent


def make_speed_dating(tmp_path):
    """Both sides of one date, and a date whose partner id is missing, written the way the file is:
    Mac Roman text, and money with thousands separators."""
    base = {column: 5 for column in speed_dating.SOURCE_COLUMNS} | {"samerace": 1}
    rows = [
        {**base, "iid": 1, "pid": 11, "gender": 0, "dec": 1, "dec_o": 1, "match": 1, "income": "55,080.00",
         "like": 7, "date": 3, "date_3": 1},
        {**base, "iid": 11, "pid": 1, "gender": 1, "dec": 1, "dec_o": 1, "match": 1, "income": "", "date_3": 0},
        {**base, "iid": 2, "pid": "", "gender": 0, "dec": 0, "dec_o": 1, "match": 0, "date_3": ""},
    ]
    for row in rows:
        row["undergra"] = "Ecole Normale Supérieure"  # a column the table leaves out
    path = tmp_path / "Speed Dating Data.csv"
    pd.DataFrame(rows).to_csv(path, index=False, encoding="mac_roman")
    return path


def make_hcmst(tmp_path):
    """Three 2017 respondents, written as Stata value labels the way the HCMST file stores them."""
    columns = {var: [1.0, 2.0, 3.0] for var in hcmst.NUMBERS.values()}
    columns |= {var: pd.Categorical(["a", "b", "a"]) for var in hcmst.LABELS.values()}
    columns |= {var: pd.Categorical(["yes", "no", "Refused"]) for var in hcmst.FLAGS.values()}
    columns |= {
        "caseid_new": [101, 102, 103],
        "w1_ppgender": pd.Categorical(["Female", "Male", "Female"]),
        "w1_q4": pd.Categorical(["[Partner Name] is Male", None, "[Partner Name] is Other, please specify"]),
        "w1_q24_met_online": pd.Categorical(["yes", "no", None]),  # not asked: never had a partner
        "w1_q9": [34.0, -1.0, 40.0],  # partner age; -1 is a refusal
        "w1_same_sex_couple": pd.Categorical(["NOT same-sex souple", "same_sex_couple", "NOT same-sex souple"]),
        "w1_q10": pd.Categorical(["Bachelor\x92s degree", "a", "a"]),  # a Windows-1252 apostrophe, as in the file
        "w1_q40": [1, -1, 1],  # -1 has no label
        "w2_surveyed": pd.Categorical(["yes", "no", "no"]),
        "w3_surveyed": pd.Categorical(["yes", "yes", "no"]),
    }
    path = tmp_path / "hcmst.dta"
    pd.DataFrame(columns).to_stata(path, write_index=False, version=117, value_labels={"w1_q40": {1: "Tinder"}})
    return path


def run(tmp_path, **overrides):
    paths = {
        "raw_dir": make_raw(tmp_path),
        "db_path": tmp_path / "explorer.duckdb",
        "webis_path": tmp_path / "missing.parquet",
        "transcripts_dir": tmp_path / "private" / "transcripts",
        "private_db_path": tmp_path / "private" / "transcripts.duckdb",
        "extractions_dir": tmp_path / "no-extractions",
        "embeddings_dir": tmp_path / "no-embeddings",
        "speed_dating_path": tmp_path / "no-speed-dating.csv",
        "hcmst_path": tmp_path / "no-hcmst.dta",
    }
    return build(**{**paths, **overrides})


def test_builds_posts_and_videos(tmp_path):
    counts = run(tmp_path)
    con = duckdb.connect(str(tmp_path / "explorer.duckdb"))
    assert con.execute("SELECT count(*) FROM videos").fetchone() == (1,)
    rows = dict(con.execute("SELECT platform, count(*) FROM posts GROUP BY platform").fetchall())
    assert rows == {"youtube": 1, "bluesky": 2, "reddit": 1}  # empty comment dropped, duplicates stored once
    assert con.execute("SELECT channel FROM posts WHERE platform = 'youtube'").fetchone() == ("Hec Speaks",)
    assert counts["skipped"] == 1


def test_loads_webis_when_present(tmp_path):
    counts = run(tmp_path, webis_path=make_webis(tmp_path))
    assert counts["duplicates"] == 1
    con = duckdb.connect(str(tmp_path / "explorer.duckdb"))
    rows = con.execute(
        "SELECT post_id, channel, url, text FROM posts WHERE platform = 'reddit' ORDER BY post_id"
    ).fetchall()
    # Only submissions (t3_ ids) get a link: a comment's link needs its thread id, which Webis lacks.
    assert rows == [
        ("reddit:c0r2xyz", "relationships", None, "Talk to her."),
        ("reddit:t3_1l7a", "dating", "https://www.reddit.com/r/dating/comments/1l7a/", "Is 5'9 too short?"),  # Arctic
        ("reddit:t3_abc12", "dating_advice", "https://www.reddit.com/r/dating_advice/comments/abc12/",
         "Too picky?\n\nI only date tall men.\n\nTL;DR: Am I too picky"),
    ]


def test_loads_preferences_from_full_runs_only(tmp_path):
    extractions = make_extractions(tmp_path)
    run(tmp_path, extractions_dir=extractions)
    counts = run(tmp_path, extractions_dir=extractions)  # a rebuild doesn't duplicate them
    assert counts["preferences"] == 2
    assert counts["preferences_unlinked"] == 1  # youtube:gone has no post to link to
    con = duckdb.connect(str(tmp_path / "explorer.duckdb"))
    assert con.execute(
        "SELECT post_id, model, prompt_version, topic, stance, dealbreaker, quote, source_url FROM preferences "
        "ORDER BY post_id"
    ).fetchall() == [
        ("reddit:t3_1l7a", "claude-haiku-5-5", "v1", "height", "claims", None, "Is 5'9 too short?",
         "https://www.reddit.com/r/dating/comments/1l7a/"),
        ("youtube:c1", "claude-haiku-5-5", "v1", "height", "claims", None, "Height is overrated.",
         "https://www.youtube.com/watch?v=v1&lc=c1"),
    ]


def test_loads_embeddings_for_collected_posts(tmp_path):
    counts = run(tmp_path, embeddings_dir=make_embeddings(tmp_path))
    assert counts["embeddings"] == 1
    con = duckdb.connect(str(tmp_path / "explorer.duckdb"))
    assert con.execute("SELECT post_id, model, len(embedding) FROM post_embeddings").fetchall() == [
        ("youtube:c1", "bge-small-en-v1.5", EMBEDDING_DIM),
    ]


def test_transcripts_go_to_the_private_db_only(tmp_path):
    make_transcript(tmp_path)
    counts = run(tmp_path)
    assert counts["transcript_segments"] == 2
    private = duckdb.connect(str(tmp_path / "private" / "transcripts.duckdb"))
    assert private.execute("SELECT model, role, start_s FROM transcript_segments ORDER BY seg").fetchall() == [
        ("gemini-4-hydrogen", "creator", 0), ("gemini-4-hydrogen", "clip", 30),
    ]
    public = duckdb.connect(str(tmp_path / "explorer.duckdb"))
    tables = {row[0] for row in public.execute("SHOW TABLES").fetchall()}
    assert "transcript_segments" not in tables


def test_loads_speed_dates(tmp_path):
    counts = run(tmp_path, speed_dating_path=make_speed_dating(tmp_path))
    assert counts["speed_dates"] == 3
    con = duckdb.connect(str(tmp_path / "explorer.duckdb"))
    assert con.execute(
        "SELECT iid, pid, gender, dec, dec_o, match, income, liking, date_freq, date_3 FROM speed_dates ORDER BY iid"
    ).fetchall() == [
        (1, 11, "woman", True, True, True, 55080.0, 7.0, 3, True),
        (2, None, "woman", False, True, False, 5.0, 5.0, 5, None),
        (11, 1, "man", True, True, True, None, 5.0, 5, False),
    ]
    columns = {row[0] for row in con.execute("DESCRIBE speed_dates").fetchall()}
    assert "undergra" not in columns


def test_loads_couples(tmp_path):
    counts = run(tmp_path, hcmst_path=make_hcmst(tmp_path))
    assert counts["couples"] == 3
    con = duckdb.connect(str(tmp_path / "explorer.duckdb"))
    assert con.execute(
        "SELECT caseid, gender, partner_gender, partner_age, same_sex_couple, partner_education, met_online,"
        " lives_with_partner, app_most_used FROM couples ORDER BY caseid"
    ).fetchall() == [
        (101, "woman", "man", 34, False, "Bachelor’s degree", True, True, "Tinder"),
        (102, "man", None, None, True, "a", False, False, None),
        (103, "woman", "other", 40, False, "a", None, None, "Tinder"),  # lives_with_partner: refused
    ]


def test_survey_tables_are_empty_without_their_files(tmp_path):
    counts = run(tmp_path)
    assert counts["speed_dates"] == 0 and counts["couples"] == 0
    con = duckdb.connect(str(tmp_path / "explorer.duckdb"))
    assert con.execute("SELECT count(*) FROM speed_dates").fetchone() == (0,)
    assert con.execute("SELECT count(*) FROM couples").fetchone() == (0,)
