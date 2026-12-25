import numpy as np
import pandas as pd
import pytest

from relationship_explorer.library import Card, Library, clean, slug

WORDS = ["cheat", "happy", "age", "income"]


def embed(texts):
    """Stands in for the real model: one number per word it knows."""
    return [[float(w in t.lower()) for w in WORDS] + [0.1] for t in texts]


def one(values, label="Some question", words=None, **extra):
    frame, columns = clean(pd.DataFrame({"q": values} | extra), {"q": label}, {"q": words} if words else None)
    return (frame["q"], columns[0]) if columns else (None, None)


def test_codes_become_words_and_refusals_become_missing():
    values, column = one([1, 2, 9, 8] * 30, words={1: "yes", 2: "no", 8: "Don't know", 9: "REFUSED"})
    assert column.kind == "answer" and column.answers == ["yes", "no"] and column.people == 60
    assert values.dropna().unique().tolist() == ["yes", "no"]


@pytest.mark.parametrize("values, highest, lowest", [
    ([1, 4, 7, 99] * 20, 7, 1), ([0, 3, 12, 999] * 20, 12, 0), ([18, 50, 70, 99] * 20, 99, 18),  # someone can be 99
    ([1, 3, 5, -9] * 20, 5, 1), ([-10, -1, 0, 9] * 20, 9, -10)])
def test_codes_that_look_like_numbers_are_missing(values, highest, lowest):
    numbers, column = one(values)
    assert column.kind == "number" and (numbers.max(), numbers.min()) == (highest, lowest)


def test_a_label_on_one_number_keeps_it_only_when_it_is_that_number():
    ages, column = one([20, 35, 60, 89] * 20, words={89: "89 or older"})
    assert column.kind == "number" and ages.max() == 89
    partners, _ = one([0, 2, 100, 990] * 20, words={990: "dash or slash"})
    assert partners.max() == 100


def test_true_and_false_become_yes_and_no():
    assert one([True, False] * 40)[1].answers == ["yes", "no"] or one([True, False] * 40)[1].answers == ["no", "yes"]
    assert set(one(pd.Series([True, False, None] * 40, dtype=object))[1].answers) == {"yes", "no"}


@pytest.mark.parametrize("values", [[1, 2] * 20, [3] * 200, [f"free text {i}" for i in range(200)]])
def test_columns_that_cant_be_charted_are_left_out(values):  # too few, always the same, all different
    assert one(values) == (None, None)


def test_a_column_nobody_can_explain_is_left_out():
    assert clean(pd.DataFrame({"q17b": [1, 2, 3] * 40}), {"q17b": ""})[1] == []


def test_the_years_a_question_was_asked():
    frame = pd.DataFrame({"year": [1990] * 60 + [2000] * 60 + [2010] * 60, "q": [None] * 60 + [1, 2] * 60})
    _, columns = clean(frame, {"q": "Happy", "year": "Year"}, {"q": {1: "yes", 2: "no"}}, time="year")
    assert columns[0].span == "asked 2000 to 2010"


@pytest.fixture
def library(tmp_path):
    made = Library(tmp_path, embed)
    for title, label in (("Big Survey", "Ever cheated"), ("Money Study", "Income")):
        frame, columns = clean(pd.DataFrame({"q": [1.0, 2, 3] * 40, "age": np.arange(120.0)}), {"q": label, "age": "Age"})
        made.save(Card(slug=slug(title), title=title, publisher="p", url="https://a.org", who="adults", years="2020", rows=120,
                       always=["age"], columns=columns), frame)
    return made


def test_a_saved_dataset_comes_back(library):
    assert [c.title for c in library.cards()] == ["Big Survey", "Money Study"]
    card = library.card("big-survey")
    assert library.load(card, ["q", "q"])["q"].tolist() == [1, 2, 3] * 40
    assert library.card("../secrets") is None and library.card("nothing") is None


def test_search_finds_the_closest_columns_and_adds_the_usual_ones(library):
    found = library.search(["Is it right?", "Why do people cheat?"], most=1)
    assert {k: [c.name for c in v] for k, v in found.items()} == {"big-survey": ["q", "age"]}
    assert list(library.search(["cheat"], only=["money-study"])) == ["money-study"]


def test_each_phrase_gets_its_turn_and_a_small_dataset_is_shown_whole(tmp_path):
    def embed(texts):  # "loud" is close to many columns, "quiet" only to one
        return [[1.0, 0.0] if "loud" in t else [0.0, 0.5] if "quiet" in t else [0.6, 0.8] for t in texts]

    made = Library(tmp_path, embed)
    frame = pd.DataFrame({f"c{i}": range(60) for i in range(20)})
    for title, many in (("Big", 20), ("Small", 3)):
        columns = clean(frame, {f"c{i}": f"{title} quiet thing" if i == many - 1 else f"{title} loud thing" for i in range(many)})[1]
        made.save(Card(slug=title.lower(), title=title, publisher="p", url="u", who="one adult", years="2020", rows=60, columns=columns), frame)
    assert "c19" in [c.name for c in made.search(["loud", "quiet"], most=6)["big"]]
    assert len(made.search(["loud"], most=1, only=["small"])["small"]) == 3


@pytest.mark.parametrize("ends", [("1 - Not at all", "5 - Extremely"), ("Not at all1", "Extremely5")])
def test_a_rating_scale_with_words_at_its_ends_is_a_number(ends):
    frame, columns = clean(pd.DataFrame({"q": [ends[0], "2", "3", "4", ends[1]] * 20}), {"q": "Jealous of [QID6-ChoiceTextEntryValue-1]"})
    assert columns[0].kind == "number" and columns[0].label == "Jealous of their partner (1 = Not at all, 5 = Extremely)"
    assert sorted(frame["q"].unique()) == [1, 2, 3, 4, 5]
    coded = clean(pd.DataFrame({"q": [1, 2, 3, 4, 5] * 20}), {"q": "Jealous"}, {"q": {1: ends[0], 2: "2", 3: "3", 4: "4", 5: ends[1]}})[1]
    assert coded[0].kind == "number" and "5 = Extremely" in coded[0].label


def test_codes_kept_as_loose_values_still_become_words():
    codes = pd.Series([1, 2, 3, 4] * 30, dtype=object)
    assert one(codes, words={1: "married", 2: "widowed", 3: "divorced", 4: "never married"})[1].answers[0] == "married"
    wanted = one(pd.Series([0, 1, 2, 3, 8] * 30, dtype=object), words={7: "7 or more", 8: "as many as you want"})[0]
    assert wanted.max() == 3


def test_answers_that_only_mention_numbers_stay_answers():
    column = one([1, 2, 3, 4] * 30, words={1: "1 partner", 2: "2 partners", 3: "3 partners", 4: "5-10 partners"})[1]
    assert column.kind == "answer" and column.answers[0] == "1 partner"


def test_people_a_yes_or_no_question_doesnt_apply_to_are_not_a_no():
    column = one([1, 2, 3] * 40, words={1: "yes", 2: "no", 3: "never married"})[1]
    assert column.answers == ["yes", "no"] and column.people == 80
    assert one([1, 2, 3] * 40, words={1: "very", 2: "not too", 3: "never"})[1].people == 120  # answers like any other
