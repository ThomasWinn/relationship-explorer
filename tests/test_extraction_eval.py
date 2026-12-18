import json
from collections import Counter

import duckdb
import pytest

from relationship_explorer.db import create_tables, insert_rows
from relationship_explorer.extraction_eval import (
    check_label,
    flagged,
    post_key,
    sample,
    save_label,
)
from relationship_explorer.schema import Post
from relationship_explorer.storage import read_jsonl

DID = "did:plc:abc"
FETCHED = "2026-12-15T09:00:00+00:00"


def post(post_id, text):
    return Post(post_id=post_id, platform=post_id.split(":")[0], text=text, fetched_at=FETCHED)


@pytest.fixture
def con():
    con = duckdb.connect(":memory:")
    create_tables(con)
    insert_rows(con, "posts", [post(f"youtube:c{i}", "He has to be tall." if i < 120 else "Love it.")
                               for i in range(620)]
                + [post(f"bluesky:at://{DID}/app.bsky.feed.post/{i}", "No kids." if i < 80 else "New game day!")
                   for i in range(380)]
                + [post(f"reddit:t3_{i}", "He has to be tall.") for i in range(500)])
    yield con
    con.close()


def test_key_holds_no_account_id():
    key = post_key(f"bluesky:at://{DID}/app.bsky.feed.post/a")
    assert len(key) == 16 and "did" not in key
    assert key == post_key(f"bluesky:at://{DID}/app.bsky.feed.post/a")


@pytest.mark.parametrize("text, expected", [
    ("Disrespect is a dealbreaker for me", True),
    ("He has to be 6'2 or I'm not interested", True),
    ("Height doesn't matter to me", True),
    ("Love it.", False),
    ("Camera quality fire ngl", False),
])
def test_flags_posts_likely_to_state_a_preference(text, expected):
    assert flagged(text) is expected


def test_sample_follows_the_platform_mix_and_favors_flagged_posts(con):
    rows = sample(con, n=150, n_tune=50)
    assert Counter((r["platform"], r["flagged"], r["split"]) for r in rows) == {
        ("youtube", True, "tune"): 22, ("youtube", False, "tune"): 9,
        ("bluesky", True, "tune"): 13, ("bluesky", False, "tune"): 6,
        ("youtube", True, "test"): 43, ("youtube", False, "test"): 19,
        ("bluesky", True, "test"): 27, ("bluesky", False, "test"): 11,
    }
    assert len({r["key"] for r in rows}) == 150
    assert not any(r["key"] == post_key("reddit:t3_1") for r in rows)


def test_weights_stand_for_every_post(con):
    # In each split, the weights add up to the 1,000 YouTube and Bluesky posts.
    for split in ("tune", "test"):
        total = sum(r["weight"] for r in sample(con, n=150, n_tune=50) if r["split"] == split)
        assert total == pytest.approx(1000, abs=1)


def test_sample_is_the_same_every_run_for_a_seed(con):
    assert sample(con, n=150, n_tune=50) == sample(con, n=150, n_tune=50)
    assert sample(con, n=150, n_tune=50, seed="other") != sample(con, n=150, n_tune=50)


TEXT = "As a 31F I need a man who's at least 6ft."


def test_label_keeps_offsets_not_text():
    row = check_label("k1", "tune", [{"topic": "height", "stance": "wants", "dealbreaker": True,
                                      "speaker_gender": "woman", "speaker_age": 31, "start": 9, "end": 40}], TEXT)
    assert row["preferences"] == [{"topic": "height", "stance": "wants", "dealbreaker": True,
                                   "speaker_gender": "woman", "speaker_age": 31, "start": 9, "end": 40}]
    assert "6ft" not in json.dumps(row)


@pytest.mark.parametrize("bad", [
    {"topic": "zodiac", "stance": "wants", "start": 9, "end": 40},
    {"topic": "height", "stance": "wants", "start": 9, "end": 400},
    {"topic": "height", "stance": "wants", "start": 20, "end": 20},
])
def test_bad_label_rows_are_refused(bad):
    with pytest.raises(ValueError):
        check_label("k1", "tune", [bad], TEXT)


def test_claims_lose_their_dealbreaker():
    row = check_label("k1", "tune", [{"topic": "height", "stance": "claims", "dealbreaker": True,
                                      "start": 9, "end": 40}], TEXT)
    assert row["preferences"][0]["dealbreaker"] is None


def test_saving_a_label_replaces_that_post_only(tmp_path):
    path = tmp_path / "labels.jsonl"
    order = {"k1": 0, "k2": 1}
    save_label({"key": "k2", "split": "test", "preferences": []}, path, order)
    save_label({"key": "k1", "split": "tune", "preferences": []}, path, order)
    save_label({"key": "k1", "split": "tune", "preferences": [{"topic": "height"}]}, path, order)
    assert [(r["key"], len(r["preferences"])) for r in read_jsonl(path)] == [("k1", 1), ("k2", 0)]
