import duckdb
import pytest
from pydantic import ValidationError

from relationship_explorer.db import create_tables, insert_preference
from relationship_explorer.schema import Preference

VALID_RECORDS = [
    {
        "post_id": "reddit:t3_abc123",
        "model": "claude-haiku-5-5",
        "prompt_version": "v1",
        "topic": "height",
        "stance": "wants",
        "dealbreaker": True,
        "speaker_gender": "woman",
        "speaker_age": 27,
        "quote": "He has to be at least 6 feet, no exceptions.",
        "source_url": "https://www.reddit.com/r/dating_advice/comments/abc123/",
    },
    {
        "post_id": "youtube:Ugx123",
        "model": "claude-haiku-5-5",
        "prompt_version": "v1",
        "topic": "money",
        "stance": "claims",
        "quote": "Everyone says money doesn't matter until rent is due.",
        "source_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ&lc=Ugx123",
    },
]


@pytest.fixture
def con():
    con = duckdb.connect(":memory:")
    create_tables(con)
    yield con
    con.close()


@pytest.mark.parametrize("record", VALID_RECORDS)
def test_valid_record_passes(con, record):
    pref = Preference.model_validate(record)
    insert_preference(con, pref)

    columns = list(record)
    row = con.execute(f"SELECT {', '.join(columns)} FROM preferences").fetchone()
    assert dict(zip(columns, row)) == record


def test_bad_topic_fails_in_model():
    with pytest.raises(ValidationError):
        Preference.model_validate({**VALID_RECORDS[0], "topic": "zodiac_sign"})


def test_bad_topic_fails_in_table(con):
    with pytest.raises(duckdb.ConstraintException, match="topic"):
        con.execute(
            "INSERT INTO preferences (post_id, model, prompt_version, topic, stance, quote, source_url)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            ["youtube:x", "claude-haiku-5-5", "v1", "zodiac_sign", "wants", "Must be a Scorpio.",
             "https://example.com/post"],
        )


@pytest.mark.parametrize("stance", ["indifferent", "claims"])
def test_only_wants_and_avoids_carry_dealbreaker(stance):
    # "Doesn't matter to me" and claims about other people can't be deal-breakers.
    pref = Preference.model_validate({**VALID_RECORDS[0], "stance": stance, "dealbreaker": True})
    assert pref.dealbreaker is None


def test_gender_is_one_of_a_few_values():
    with pytest.raises(ValidationError):
        Preference.model_validate({**VALID_RECORDS[0], "speaker_gender": "female"})
