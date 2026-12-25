"""Preference functions, on a small database counted by hand."""

import duckdb
import pytest
from pydantic import ValidationError

from relationship_explorer.db import create_tables
from relationship_explorer.queries import (
    Filters,
    Result,
    count_preferences,
    data_coverage,
    get_quotes,
)

POSTS = [  # post_id, platform, posted_at
    ("youtube:a", "youtube", "2024-05-01"),
    ("youtube:b", "youtube", "2025-05-01"),
    ("bluesky:c", "bluesky", "2025-06-01"),
    ("reddit:d", "reddit", None),
    ("youtube:silent", "youtube", "2023-01-01"),
]
PREFERENCES = [  # post_id, topic, stance, dealbreaker, speaker_gender, quote
    ("youtube:a", "height", "wants", True, "woman", "Tall and rich or nothing."),
    ("youtube:a", "money", "wants", True, "woman", "Tall and rich or nothing."),
    ("youtube:b", "height", "avoids", False, None, "I'd rather not date short guys."),
    ("bluesky:c", "height", "claims", None, None, "Women only date tall guys."),
    ("reddit:d", "height", "indifferent", None, "man", "Height doesn't matter to me."),
]


@pytest.fixture
def con():
    con = duckdb.connect(":memory:")
    create_tables(con)
    for post_id, platform, posted_at in POSTS:
        con.execute("INSERT INTO posts VALUES (?, ?, NULL, 'a channel', ?, 'text', ?::TIMESTAMPTZ, now())",
                    [post_id, platform, f"https://example.com/{post_id}", posted_at and f"{posted_at} 00:00:00+00"])
    for post_id, topic, stance, dealbreaker, gender, quote in PREFERENCES:
        con.execute("INSERT INTO preferences VALUES (?, 'm', 'v1', ?, ?, ?, ?, NULL, ?, ?)",
                    [post_id, topic, stance, dealbreaker, gender, quote, f"https://example.com/{post_id}"])
    yield con
    con.close()


def by_label(result):
    return {r["label"]: r for r in result.rows}


def test_a_post_with_two_topics_counts_once(con):
    result = count_preferences(con, Filters())
    assert result.n == 4 and result.unit == "posts"
    assert [r["label"] for r in result.rows] == ["all"] and result.rows[0]["posts"] == 4


def test_dealbreaker_share_is_of_posts_with_their_own_preference(con):
    # Four posts mention height, but only two state a want or an avoid, and one of those is a dealbreaker.
    row = count_preferences(con, Filters(topic="height")).rows[0]
    assert (row["posts"], row["own"], row["dealbreakers"], row["dealbreaker_share"]) == (4, 2, 1, 0.5)


def test_share_is_empty_when_nobody_states_their_own_preference(con):
    row = count_preferences(con, Filters(stance="claims")).rows[0]
    assert row["own"] == 0 and row["dealbreaker_share"] is None


def test_groups_are_largest_first_and_the_total_is_not_their_sum(con):
    result = count_preferences(con, Filters(), group_by="topic")
    assert [(r["label"], r["posts"]) for r in result.rows] == [("height", 4), ("money", 1)]
    assert result.n == 4


def test_unstated_gender_is_named(con):
    rows = by_label(count_preferences(con, Filters(), group_by="speaker_gender"))
    assert rows["not stated"]["posts"] == 2


def test_no_match_is_an_empty_result(con):
    for group_by in (None, "topic"):
        result = count_preferences(con, Filters(topic="religion"), group_by=group_by)
        assert result.n == 0 and result.rows == [] and result.thin
    assert get_quotes(con, Filters(topic="religion")).rows == []


def test_undated_posts_leave_year_filters_and_groups_and_are_noted(con):
    years = count_preferences(con, Filters(), group_by="year")
    assert [(r["label"], r["posts"]) for r in years.rows] == [("2024", 1), ("2025", 2)]
    assert years.n == 3 and "1 post has no date" in years.note
    since = count_preferences(con, Filters(year_from=2025))
    assert since.n == 2 and "1 post has no date" in since.note
    assert count_preferences(con, Filters()).note == ""


def test_years_are_utc(con):
    con.execute("SET TimeZone = 'Australia/Melbourne'")
    con.execute("UPDATE posts SET posted_at = '2024-12-31 20:00:00+00' WHERE post_id = 'youtube:b'")
    assert count_preferences(con, Filters(year_to=2024)).n == 2
    assert {r["date"] for r in get_quotes(con, Filters(year_to=2024)).rows} == {"2024-05-01", "2024-12-31"}


def test_a_quote_on_two_topics_comes_back_once(con):
    result = get_quotes(con, Filters(speaker_gender="woman"))
    assert len(result.rows) == 1 and result.n == 1
    row = result.rows[0]
    assert row["topics"] == ["height", "money"] and row["quote"] == "Tall and rich or nothing."
    assert row["url"] == "https://example.com/youtube:a" and row["date"] == "2024-05-01"


def test_quotes_are_limited_steady_and_say_how_many_matched(con):
    first = get_quotes(con, Filters(), limit=2)
    assert len(first.rows) == 2 and first.n == 4
    assert first.rows == get_quotes(con, Filters(), limit=2).rows
    for limit in (0, 51):
        with pytest.raises(ValueError, match="limit"):
            get_quotes(con, Filters(), limit=limit)


def test_bad_filters_and_groups_are_refused(con):
    with pytest.raises(ValidationError):
        Filters(topic="zodiac")
    with pytest.raises(ValidationError):
        Filters(username="someone")
    with pytest.raises(ValueError, match="group_by"):
        count_preferences(con, Filters(), group_by="quote; DROP TABLE posts")


def test_coverage_counts_posts_with_and_without_preferences(con):
    rows = {r["platform"]: r for r in data_coverage(con).rows}
    assert (rows["youtube"]["posts_collected"], rows["youtube"]["posts_with_preferences"]) == (3, 2)
    assert rows["youtube"]["first"] == "2023-01-01" and rows["reddit"]["first"] is None


def test_thin_is_under_30():
    result = {"name": "x", "args": {}, "rows": [], "unit": "posts", "source": "s"}
    assert Result(**result, n=29).thin and not Result(**result, n=30).thin


def test_counts_by_who_a_claim_is_about_say_when_reddit_stories_are_in(con):
    assert "one ex or partner" not in count_preferences(con, Filters(), "about").note  # no Reddit claims here
    con.execute("INSERT INTO preferences VALUES ('reddit:d', 'm', 'v1', 'money', 'claims', NULL, NULL, NULL, 'q', 'u')")
    assert "one ex or partner" in count_preferences(con, Filters(), "about").note
    assert "one ex or partner" not in count_preferences(con, Filters()).note


def test_years_across_platforms_come_with_a_warning(con):
    assert "filter to one platform" in count_preferences(con, Filters(), "year").note
    assert "filter to one platform" not in count_preferences(con, Filters(platform="youtube"), "year").note
    assert "filter to one platform" not in count_preferences(con, Filters()).note
