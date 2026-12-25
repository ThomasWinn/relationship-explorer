import json
from collections import Counter

import duckdb
import pytest

from relationship_explorer.db import create_tables, insert_rows
from relationship_explorer.extraction_eval import (
    check_label,
    flagged,
    post_key,
    reddit_sample,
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


@pytest.fixture
def reddit_con():
    con = duckdb.connect(":memory:")
    create_tables(con)
    insert_rows(con, "posts", [
        Post(post_id=f"reddit:t3_{channel}{year}n{i}", platform="reddit", text="He has to be tall.", channel=channel,
             url="https://www.reddit.com/comments/a/", posted_at=f"{year}-06-01T00:00:00Z", fetched_at=FETCHED)
        for year in (2016, 2017, 2018) for channel in ("dating", "Tinder", "hingeapp") for i in range(30)]
        + [post("youtube:c1", "He has to be tall.")])
    yield con
    con.close()


def test_reddit_sample_takes_the_same_number_a_year_and_skips_the_app_subreddits(reddit_con):
    rows = reddit_sample(reddit_con, years=range(2017, 2019), per_year=20, labeled_per_year=5)
    assert Counter((r["year"], r["split"]) for r in rows) == {
        (2017, "reddit-labels"): 5, (2017, "reddit"): 15, (2018, "reddit-labels"): 5, (2018, "reddit"): 15}
    allowed = {post_key(f"reddit:t3_dating{year}n{i}") for year in (2017, 2018) for i in range(30)}
    assert len({r["key"] for r in rows}) == 40 and {r["key"] for r in rows} <= allowed
    assert rows == reddit_sample(reddit_con, years=range(2017, 2019), per_year=20, labeled_per_year=5)


def test_posts_already_read_are_never_set_aside_to_label(reddit_con):
    seen = {post_key(f"reddit:t3_dating2017n{i}") for i in range(20)}
    rows = reddit_sample(reddit_con, years=[2017], per_year=30, labeled_per_year=5, seen=seen)
    assert len(rows) == 30
    assert not seen & {r["key"] for r in rows if r["split"] == "reddit-labels"}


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


# Scoring. One post per case; labels hold offsets, predictions hold the quote text.
POST = "I need a man who's at least 6ft. Bonus if he cooks. Women want rich men."
HEIGHT = (0, 32)  # "I need a man who's at least 6ft."


def label(topic, stance, span=HEIGHT, dealbreaker=None):
    return {"topic": topic, "stance": stance, "dealbreaker": dealbreaker, "start": span[0], "end": span[1]}


def guess(topic, stance, quote="I need a man who's at least 6ft.", dealbreaker=None):
    return {"topic": topic, "stance": stance, "dealbreaker": dealbreaker, "quote": quote}


def score_one(gold, predicted, **kwargs):
    from relationship_explorer.extraction_eval import score
    return score({"k": gold}, {"k": predicted} if predicted is not None else {}, {"k": POST}, **kwargs)


def test_perfect_answer_scores_one():
    s = score_one([label("height", "wants")], [guess("height", "wants")])
    assert (s["f1"], s["precision"], s["recall"], s["quote_overlap"]) == (1.0, 1.0, 1.0, 1.0)


def test_rows_match_on_topic_and_stance():
    # Right topic, wrong stance: a miss and an extra. Topic F1 still credits it.
    s = score_one([label("height", "wants"), label("chores", "wants")],
                  [guess("height", "avoids"), guess("chores", "wants")])
    assert (s["precision"], s["recall"], s["f1"]) == (0.5, 0.5, 0.5)
    assert s["topic_f1"] == 1.0


def test_a_post_the_model_never_answered_predicts_nothing():
    s = score_one([label("height", "wants")], None)
    assert (s["recall"], s["f1"]) == (0.0, 0.0)


def test_no_preference_posts_are_right_only_when_nothing_is_predicted():
    from relationship_explorer.extraction_eval import score
    s = score({"a": [], "b": []}, {"a": [], "b": [guess("height", "wants")]}, {"a": POST, "b": POST})
    assert s["no_preference_right"] == 0.5
    assert s["precision"] == 0.0


def test_dealbreaker_is_compared_on_matched_wants_and_avoids_only():
    s = score_one([label("height", "wants", dealbreaker=True), label("money", "claims")],
                  [guess("height", "wants", dealbreaker=False), guess("money", "claims")])
    assert s["dealbreaker_agreement"] == 0.0


def test_quotes_count_as_the_same_when_they_mostly_overlap():
    whole = (0, len(POST))
    close = score_one([label("height", "wants", span=whole)],
                      [guess("height", "wants", quote="I need a man who's at least 6ft. Bonus if he cooks.")])
    far = score_one([label("height", "wants")], [guess("height", "wants", quote="Bonus if he cooks.")])
    assert (close["quote_overlap"], far["quote_overlap"]) == (1.0, 0.0)


def test_weights_count_each_post_as_the_posts_it_stands_for():
    from relationship_explorer.extraction_eval import score
    gold = {"flagged": [label("height", "wants")], "plain": [label("money", "claims")]}
    predicted = {"flagged": [guess("height", "wants")], "plain": []}
    texts = {"flagged": POST, "plain": POST}
    assert score(gold, predicted, texts)["recall"] == 0.5
    assert score(gold, predicted, texts, weights={"flagged": 1, "plain": 3})["recall"] == 0.25


def test_run_costs_come_from_the_usage_log():
    from relationship_explorer.extraction_eval import run_costs
    usage = [
        {"batch": "batch-0001", "answered": 20, "seconds": 4.0, "cost": 0.02, "preferences": 9,
         "rejected": {"duplicate": 1}},
        {"batch": None, "answered": 0, "seconds": 6.0, "cost": 0.01, "preferences": 0, "rejected": {}},
    ]
    assert run_costs(usage) == {"cost_per_1000_posts": 1.5, "seconds_per_batch": 5.0,
                                "rejected_rate": 0.1, "failed_batches": 1}


def test_bootstrap_scores_every_run_on_the_same_resampled_posts():
    from relationship_explorer.extraction_eval import bootstrap_f1, interval

    row = {"topic": "height", "stance": "wants", "dealbreaker": True, "start": 0, "end": 4}
    labels = {"a": [row], "b": [], "c": [row], "d": [row]}
    texts = {"a": "tall guy", "b": "hi", "c": "tall guy", "d": "tall guy"}
    right = {k: [{**row, "quote": "tall"}] for k in ("a", "c", "d")}
    half = {"a": [{**row, "quote": "tall"}]}
    draws = bootstrap_f1(labels, {"right": right, "half": half, "same": right}, texts, draws=200)
    assert len(draws["right"]) == len(draws["half"]) <= 200
    assert set(draws["right"]) == {1.0} and draws["same"] == draws["right"]  # paired: same posts each draw
    assert all(h <= r for h, r in zip(draws["half"], draws["right"], strict=True))
    low, high = interval(draws["half"])
    assert 0 <= low < high <= 1
