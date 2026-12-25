"""Finding posts about a question and sorting them into views. Every post here is made up."""

import duckdb
import pytest

from relationship_explorer.db import create_tables
from relationship_explorer.views import (
    MAX_PASSAGES,
    find_passages,
    is_sexual,
    mentions_minor,
)

SIZE = [["cat", "kitten"], ["size", "big", "small"]]


@pytest.fixture
def con():
    con = duckdb.connect(":memory:")
    create_tables(con)
    yield con
    con.close()


def add(con, *texts, url=True):
    start = con.execute("SELECT count(*) FROM posts").fetchone()[0]
    for i, text in enumerate(texts, start):
        con.execute("INSERT INTO posts VALUES (?, 'reddit', NULL, 'c', ?, ?, '2024-05-01 12:00+00'::TIMESTAMPTZ, now())",
                    [f"reddit:{i}", f"https://example.com/{i}" if url else None, text])


def texts(con, words=SIZE, sexual=False):
    return [p.text for p in find_passages(con, words, sexual)[0]]


def test_every_group_has_to_appear_close_together(con):
    add(con, "I like a big cat.", "I like my cat. Small ones are best.", "A cat. One. Two. Three. It is big.", "A cat.")
    assert sorted(texts(con)) == ["I like a big cat.", "I like my cat. Small ones are best."]


def test_a_passage_is_the_sentence_and_its_neighbors(con):
    add(con, "One. Two! I like a big cat. Four? Five.")
    [p] = find_passages(con, SIZE, False)[0]
    assert p.text == "Two! I like a big cat. Four?"
    assert (p.platform, p.url, p.date) == ("reddit", "https://example.com/0", "2024-05-01")


def test_a_long_passage_keeps_the_match(con):
    add(con, f"{'before ' * 200}. I like a big cat. {'after ' * 200}.")
    [text] = texts(con)
    assert "I like a big cat." in text and len(text) <= 600


def test_words_match_whole_with_simple_endings_in_any_case(con):
    add(con, "KITTENS have sizes.", "Catalog size.", "A big caterpillar.")
    assert texts(con) == ["KITTENS have sizes."]


def test_symbols_in_words_are_matched_as_written(con):
    add(con, "We split it 50/50 (always).", "We split it 50 50.")
    assert texts(con, [["50/50", "("]]) == ["We split it 50/50 (always)."]


def test_posts_without_a_link_and_repeats_are_left_out(con):
    add(con, "I like a big cat.", "I like  a BIG cat.")
    add(con, "My big cat.", url=False)
    found, matched = find_passages(con, SIZE, False)
    assert len(found) == 1 and matched == 1


def test_over_the_limit_opinions_in_the_first_person_come_first(con):
    add(con, *(f"Cat number {i} is big." for i in range(MAX_PASSAGES + 20)), "My cat is big.", "I prefer my cat big.",
        "I say big cats scratch.")
    found, matched = find_passages(con, SIZE, False, ["scratches too much", "doesn't matter"])
    assert len(found) == MAX_PASSAGES and matched == MAX_PASSAGES + 23
    assert {p.text for p in found[:2]} == {"I prefer my cat big.", "I say big cats scratch."}
    assert found[2].text == "My cat is big."


@pytest.mark.parametrize("text", [
    "I (17F) said so.", "He is 16 years old.", "My [15m] friend", "a 9-year-old", "She's 14.", "when I was twelve",
    "teenagers", "in high school", "she was underage", "our kids", "a child", "12yo", "f16 here", "at age 13", "a minor"])
def test_mentions_of_anyone_under_18(text):
    assert mentions_minor(text)


@pytest.mark.parametrize("text", ["I (27F) said so.", "We dated 5 years.", "He is 6 inches.", "18 and over", "She's 25.",
                                  "a minor problem", "15 minutes", "20yo"])
def test_adults_and_other_numbers_are_not_minors(text):
    assert not mentions_minor(text)


def test_only_sexual_questions_drop_posts_that_mention_a_minor(con):
    add(con, "I like a big cat. That was years ago. Our kids agree. We are all fine. I am 40.")
    assert texts(con, sexual=True) == [] and len(texts(con, sexual=False)) == 1


def test_what_counts_as_a_sexual_question():
    assert is_sexual("What penis size do women prefer?") and is_sexual("Is it ok?", "sex on the first date")
    assert not is_sexual("Do couples sleep in separate beds?", "bed", "bedroom") and not is_sexual("same-sex marriage age")
