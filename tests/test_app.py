"""The Streamlit page, run without a browser on a small database."""

from pathlib import Path

import duckdb
import pytest
from streamlit.testing.v1 import AppTest

from relationship_explorer import agent, queries
from relationship_explorer.db import create_tables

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
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")  # set, so .env can't turn tracing on in a test
    return AppTest.from_file(APP, default_timeout=20)


def ask(app, monkeypatch, reply):
    monkeypatch.setattr(agent, "ChatModel", lambda: None)
    monkeypatch.setattr(agent, "ask", lambda question, model, con, langfuse: reply(con))
    app.run()
    app.text_input[0].input("How often?")
    return app.button[0].click().run()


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


def test_an_answer_shows_its_result_quote_and_problems(app, monkeypatch):
    def reply(con):
        filters = queries.Filters(topic="height")
        results = {"r1": queries.count_preferences(con, filters), "r2": queries.get_quotes(con, filters)}
        answer = agent.Answer(headline="25 want ![x](http://evil.test/a.png)", result_ids=["r1"], quote_ids=["r2q1"],
                              caveat="Few posts.", can_answer=True)
        return agent.Reply(answer=answer, results=results, problems=["No result holds the number 9."])

    ask(app, monkeypatch, reply)
    assert not app.exception
    assert "No result holds the number 9" in app.error[0].value
    assert "![x](" not in app.subheader[0].value
    assert [h.value for h in app.header] == ["What people say", "What the data holds"]


def test_an_unreachable_model_shows_one_sentence(app, monkeypatch):
    ask(app, monkeypatch, lambda con: agent.Reply(problems=["The model can't be reached."]))
    assert not app.exception and len(app.error) == 1
