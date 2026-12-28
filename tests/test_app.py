"""The Streamlit page, run without a browser on a small database."""

from pathlib import Path

import duckdb
import pytest
from streamlit.testing.v1 import AppTest

from relationship_explorer import answer, queries
from relationship_explorer.charts import Chart
from relationship_explorer.db import create_tables
from relationship_explorer.review import improve

APP = Path(__file__).parents[1] / "app.py"
ODD = "**Tall** <b>only</b>, $5 or $6"


@pytest.fixture
def app(tmp_path, monkeypatch):
    path = tmp_path / "small.duckdb"
    with duckdb.connect(str(path)) as con:
        create_tables(con)
        for i in range(25):
            url = f"https://example.com/{i}"
            con.execute("INSERT INTO posts VALUES (?, 'youtube', NULL, 'c', ?, 'text', '2024-05-01'::TIMESTAMPTZ, now())",
                        [f"youtube:{i}", url])
            con.execute("INSERT INTO preferences VALUES (?, 'm', 'v1', 'height', 'wants', ?, NULL, NULL, ?, ?)",
                        [f"youtube:{i}", i < 5, ODD if i == 0 else f"Tall, please {i}.", url])
    monkeypatch.setattr(queries, "open_db", lambda: duckdb.connect(str(path), read_only=True))
    monkeypatch.setattr(answer, "ANSWERS_PATH", tmp_path / "answers.duckdb")
    for name in ("save", "saved", "recent"):  # their default path is fixed when the module loads
        real = getattr(answer, name)
        monkeypatch.setattr(answer, name, lambda *a, real=real, **k: real(*a, path=tmp_path / "answers.duckdb", **k))
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")  # set, so .env can't turn tracing on in a test
    return AppTest.from_file(APP, default_timeout=20)


CHART = Chart(title="It *held* steady", subtitle="Ever cheated", spec={"mark": "bar", "data": {"values": [{"a": 1}]}, "encoding": {
    "x": {"field": "a", "type": "quantitative"}}}, findings=[], source="A survey", url="https://example.com/s")


def ask(app, monkeypatch, asked=None, **page):
    def answered(question, tell, review):
        assert review is improve
        (asked if asked is not None else []).append(question)
        tell("1 chart from datasets")
        return answer.Page(question=question, **page)

    monkeypatch.setattr(answer, "answer", answered)
    app.run()
    app.text_input[0].input("How often?")
    return next(b for b in app.button if b.label == "Ask").click().run()


def test_query_counts_posts_and_marks_thin_data(app):
    app.run()
    app.selectbox(key="topic").select("height").run()
    assert not app.exception
    assert [(m.label, m.value) for m in app.metric] == [
        ("Posts", "25"), ("State their own want or avoid", "25"), ("Call it a dealbreaker", "5")]
    assert any("Too little data to say: 25 posts" in w.value for w in app.warning)


@pytest.mark.parametrize("group", list(queries.GROUPS))
def test_every_grouping_draws(app, group):
    app.run()
    app.selectbox(key="group").select(group).run()
    assert not app.exception


def test_a_quote_shows_exactly_as_written(app):
    app.run()
    assert f"“{ODD}”" in [t.value for t in app.text]


def said(quote):
    return queries.Result(name="sort_posts", args={}, rows=[{"view": "wants <b>tall</b>", "posts": 12, "own": 12, "reported": 0, "quotes": [
        {"quote": quote, "url": "https://example.com/1", "platform": "reddit", "date": None}]}], n=12, unit="posts", source="Posts.")


def test_an_answer_shows_every_part(app, monkeypatch):
    ask(app, monkeypatch, headline="15% ![x](http://evil.test/a.png)", charts=[CHART], takeaway="Most want it.", said=said("Hi"), gap="They agree.")
    assert not app.exception
    assert [h.value for h in app.subheader] == ["What actually happens", "What people say online", "The gap"]
    assert "![x](" not in app.header[0].value and not app.info
    assert any("A survey" in c.value and "https://example.com/s" in c.value for c in app.caption)


def test_strangers_words_cannot_add_markup(app, monkeypatch):
    ask(app, monkeypatch, headline="A.", takeaway="B.", said=said("<img src=x onerror=alert(1)>"))
    page = app.get("html")[0].proto.body
    assert "<img" not in page and "<b>tall" not in page and page.count("<i></i>") == 12 and "https://example.com/1" in page


def test_a_quote_that_brings_its_own_marks_gets_one_pair(app, monkeypatch):
    ask(app, monkeypatch, headline="A.", takeaway="B.", said=said('"Hi"'))
    assert "“Hi”" in app.get("html")[0].proto.body


def test_charts_that_are_only_close_are_marked(app, monkeypatch):
    ask(app, monkeypatch, headline="Not sure.", charts=[CHART], direct=False)
    assert "closest" in app.info[0].value


def test_nothing_found_shows_one_sentence(app, monkeypatch):
    ask(app, monkeypatch, headline="This page can't answer that yet.")
    assert not app.exception and len(app.header) and not app.subheader


def test_the_same_question_is_only_worked_out_once(app, monkeypatch):
    asked = []
    ask(app, monkeypatch, asked, headline="A.", charts=[CHART])
    app.text_input[0].input("how often")
    next(b for b in app.button if b.label == "Ask").click().run()
    assert asked == ["How often?"] and any(b.label == "How often?" for b in app.button)
    next(b for b in app.button if b.label.startswith("Search again")).click().run()
    assert len(asked) == 2 and not app.exception


def test_past_questions_are_kept_apart_from_the_starters(app):
    for question in ("What size do women prefer?", "Do opposites attract?"):  # the second is a starter too
        answer.save(answer.Page(question=question, headline="It depends.", charts=[CHART]))
    app.run()
    past = next(e for e in app.expander if e.label == "Past questions")
    assert not app.exception and [b.label for b in past.button] == ["Do opposites attract?", "What size do women prefer?"]
    assert [b.label for b in app.button].count("What size do women prefer?") == 1
    assert "How important are looks in relationships?" in [b.label for b in app.button]
