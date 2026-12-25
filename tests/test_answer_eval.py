"""The 40 questions, and filling their answer key from a database."""

from collections import Counter

import duckdb
import pytest

from relationship_explorer.answer_eval import Key, Question, fill, load_questions
from relationship_explorer.db import create_tables
from scripts.ask_ten import QUESTIONS as TEN


@pytest.fixture
def con():
    con = duckdb.connect(":memory:")
    create_tables(con)
    for i in range(1200):  # 1,200 posts on height, 200 of them dealbreakers; the last is about money too
        con.execute("INSERT INTO posts VALUES (?, 'youtube', NULL, 'c', 'u', 'text', '2024-05-01'::TIMESTAMPTZ, now())",
                    [f"youtube:{i}"])
        for topic in ("height", "money") if i == 1199 else ("height",):
            con.execute("INSERT INTO preferences VALUES (?, 'm', 'v1', ?, 'wants', ?, NULL, NULL, 'q', 'u')",
                        [f"youtube:{i}", topic, i < 200])
    yield con
    con.close()


def question(row, column="posts", percent=False, correct="{0} posts.", function="count_preferences", **args):
    key = Key(function=function, args=args, row=row, column=column, percent=percent)
    return Question(id="q1", question="?", kind="say", keys=[key], correct=correct)


def test_a_count_and_a_percent_fill_in(con):
    count = Key(function="count_preferences", args={"topic": "height"}, row={}, column="posts")
    share = Key(function="count_preferences", args={"topic": "height"}, row={}, column="dealbreaker_share", percent=True)
    q = Question(id="q1", question="?", kind="say", keys=[count, share], correct="{1} of {0} posts.")
    assert fill(q, con) == "17% of 1,200 posts."


def test_row_picks_one_row_of_many(con):
    assert fill(question({"label": "money"}, group_by="topic"), con) == "1 posts."


@pytest.mark.parametrize("bad", [
    question({"label": "religion"}, group_by="topic"),  # no such row
    question({}, group_by="topic"),  # two rows
    question({}, column="people"),  # no such column
    question({}, topic="zodiac"),  # not a filter value
    question({}, function="run_sql"),  # not a function the agents have
])
def test_a_key_that_does_not_point_at_one_number_names_its_question(con, bad):
    with pytest.raises(ValueError, match="q1"):
        fill(bad, con)


def test_the_committed_questions():
    questions = load_questions()
    assert Counter(q.kind for q in questions) == {"say": 14, "do": 10, "compare": 6, "both": 5, "cannot": 5}
    assert len({q.id for q in questions}) == len({q.question for q in questions}) == 40
    assert not {q.question for q in questions} & set(TEN)
    assert all(bool(q.keys) == (q.kind != "cannot") for q in questions)
    assert all(f"{{{i}}}" in q.correct for q in questions for i in range(len(q.keys)))
