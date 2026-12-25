"""The live page's database: the same results as the full one, without the post text."""

import duckdb
import pytest
from test_survey_queries import date

from relationship_explorer import queries
from relationship_explorer.agent import Answer, Reply
from relationship_explorer.db import create_tables
from relationship_explorer.live import build_live, saved_answers
from relationship_explorer.queries import Filters

YES_NO = [*queries._HOW_MET, "dated_others_past_year", "used_app_past_year"]
WORDS = [q for q in queries.SURVEY_QUESTIONS if q != "how_met" and q not in YES_NO]
SECRET = "the rest of a long post"


@pytest.fixture
def paths(tmp_path):
    source, target = tmp_path / "full.duckdb", tmp_path / "live.duckdb"
    with duckdb.connect(str(source)) as con:
        create_tables(con)
        for i in range(4):  # posts 0 and 1 state something, 2 and 3 don't
            con.execute("INSERT INTO posts VALUES (?, 'youtube', 'video9', 'c', ?, ?, '2024-05-01'::TIMESTAMPTZ, now())",
                        [f"youtube:{i}", f"https://example.com/{i}", f"I like tall men. {SECRET}"])
        for i in range(2):
            con.execute("INSERT INTO preferences VALUES (?, 'm', 'v1', 'height', ?, NULL, NULL, NULL, 'I like tall men.', ?)",
                        [f"youtube:{i}", ("wants", "claims")[i], f"https://example.com/{i}"])
        con.execute("INSERT INTO claim_about SELECT left(sha256(post_id || chr(10) || topic || chr(10) || quote), 16), "
                    "'women', 'm', 'a1' FROM preferences WHERE stance = 'claims'")
        con.execute("INSERT INTO post_embeddings SELECT 'youtube:0', 'm', repeat([0.5], 384)")
        con.execute("INSERT INTO videos VALUES ('video9', 'c', 'reaction', 'title', ?, now(), 60, 'u', now())", [SECRET])
        for i in range(3):
            con.execute(f"INSERT INTO couples (caseid, weight, partnership, gender, age, education, {', '.join(YES_NO)}, "
                        f"{', '.join(WORDS)}, surveyed_2020, surveyed_2022) VALUES (?, 1.5, 'married', 'woman', 30, 'BA', "
                        f"{', '.join(['?'] * len(YES_NO))}, {', '.join(['?'] * len(WORDS))}, false, false)",
                        [i, *[i < 2] * len(YES_NO), *["an answer"] * len(WORDS)])
            date(con, i, "woman", i < 2, 5 + i, [20, 20, 20, 20, 10, 10])
    return source, target


def test_every_function_gives_the_same_result(paths):
    build_live(*paths, {})
    calls = [(queries.count_preferences, (Filters(), g)) for g in (None, *queries.GROUPS)]
    calls += [(queries.count_preferences, (Filters(about="women"),)), (queries.get_quotes, (Filters(),)),
              (queries.data_coverage, ()), (queries.speed_dating_stated_vs_chosen, ())]
    calls += [(queries.survey_share, (q, by)) for q in queries.SURVEY_QUESTIONS for by in (None, *queries.SURVEY_GROUPS)]
    with queries.open_db(paths[0]) as full, queries.open_db(paths[1]) as live:
        for function, args in calls:
            result = function(full, *args)
            assert result.n and function(live, *args).model_dump_json() == result.model_dump_json()  # NaN equals NaN here


def test_no_post_text_or_unused_link_is_left(paths):
    build_live(*paths, {})
    with queries.open_db(paths[1]) as con:
        assert con.execute("SELECT post_id, text, thread_id, url FROM posts ORDER BY post_id").fetchall() == [
            ("youtube:0", "", None, "https://example.com/0"), ("youtube:1", "", None, "https://example.com/1"),
            ("youtube:2", "", None, None), ("youtube:3", "", None, None)]
        assert con.execute("SELECT (SELECT count(*) FROM videos), (SELECT count(*) FROM post_embeddings)").fetchone() == (0, 0)
        assert "transcript_segments" not in {name for name, in con.execute("SHOW TABLES").fetchall()}
    assert SECRET.encode() not in paths[1].read_bytes()


def test_saved_replies_come_back_equal(paths):
    with queries.open_db(paths[0]) as full:
        results = {"r1": queries.get_quotes(full, Filters()), "r2": queries.survey_share(full, "met_online")}
        assert saved_answers(full) == {}  # the full database has none
    answer = Answer(headline="Some do.", result_ids=["r2"], quote_ids=["r1q1"], caveat="Few posts.", can_answer=True)
    saved = {"Do people meet online?": Reply(answer=answer, results=results, problems=["One."], cost=0.01)}
    build_live(*paths, saved)
    with queries.open_db(paths[1]) as con:
        assert saved_answers(con) == saved


def test_building_again_replaces_the_old_file(paths):
    build_live(*paths, {"Old?": Reply()})
    build_live(*paths, {})
    with queries.open_db(paths[1]) as con:
        assert saved_answers(con) == {}
