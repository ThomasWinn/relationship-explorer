from datetime import UTC, datetime

import duckdb
import pytest
from pydantic import ValidationError

from relationship_explorer.db import create_tables, insert_rows
from relationship_explorer.schema import Post, Video

POST = {
    "post_id": "youtube:Ugx123",
    "platform": "youtube",
    "thread_id": "dQw4w9WgXcQ",
    "channel": "Some Channel",
    "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ&lc=Ugx123",
    "text": "Height matters less than people say.",
    "posted_at": datetime(2025, 3, 1, 12, 0, tzinfo=UTC),
    "fetched_at": datetime(2026, 12, 15, 9, 30, tzinfo=UTC),
}

VIDEO = {
    "video_id": "dQw4w9WgXcQ",
    "channel": "Some Channel",
    "kind": "reaction",
    "title": "Reacting to dating TikToks",
    "description": "",
    "published_at": datetime(2025, 2, 1, tzinfo=UTC),
    "duration_s": 1260,
    "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "fetched_at": datetime(2026, 12, 15, 9, 30, tzinfo=UTC),
}


@pytest.fixture
def con():
    con = duckdb.connect(":memory:")
    create_tables(con)
    yield con
    con.close()


def test_post_round_trips(con):
    insert_rows(con, "posts", [Post.model_validate(POST)])
    columns = list(POST)
    row = con.execute(f"SELECT {', '.join(columns)} FROM posts").fetchone()
    assert dict(zip(columns, row)) == POST


def test_video_round_trips(con):
    insert_rows(con, "videos", [Video.model_validate(VIDEO)])
    columns = list(VIDEO)
    row = con.execute(f"SELECT {', '.join(columns)} FROM videos").fetchone()
    assert dict(zip(columns, row)) == VIDEO


def test_reddit_post_may_lack_url_and_date(con):
    post = Post.model_validate(
        {**POST, "post_id": "reddit:c1", "platform": "reddit", "url": None, "posted_at": None}
    )
    insert_rows(con, "posts", [post])
    assert con.execute("SELECT count(*) FROM posts").fetchone() == (1,)


def test_post_id_must_carry_its_platform():
    with pytest.raises(ValidationError):
        Post.model_validate({**POST, "post_id": "Ugx123"})


def test_empty_text_fails():
    with pytest.raises(ValidationError):
        Post.model_validate({**POST, "text": ""})


def test_duplicate_post_id_fails_in_table(con):
    post = Post.model_validate(POST)
    insert_rows(con, "posts", [post])
    with pytest.raises(duckdb.ConstraintException):
        insert_rows(con, "posts", [post])


def test_bad_platform_fails_in_table(con):
    with pytest.raises(duckdb.ConstraintException):
        con.execute(
            "INSERT INTO posts (post_id, platform, text, fetched_at) VALUES (?, ?, ?, ?)",
            ["myspace:1", "myspace", "hi", "2026-12-15T00:00:00Z"],
        )
