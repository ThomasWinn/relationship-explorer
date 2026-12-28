"""Putting an answer together from scripted workers and models. Nothing here calls a model or the network."""

import pytest

from relationship_explorer.answer import (
    MIN_POSTS,
    Lead,
    Page,
    Written,
    answer,
    recent,
    save,
    saved,
)
from relationship_explorer.charts import Chart
from relationship_explorer.extraction import Call
from relationship_explorer.queries import Result
from relationship_explorer.research import Finding
from relationship_explorer.views import NoFairCount

SPEC = {"mark": "bar", "data": {"values": []}}
CHEAT = Chart(title="Cheating held steady", subtitle="Ever cheated", spec=SPEC, findings=[], source="GSS", url="https://gss.org", facts="1991: 15%. 2022: 15%.")
AGES = Chart(title="How old they are", subtitle="", spec=SPEC, findings=[], source="GSS", url="https://gss.org", facts="Average: 48.")
STUDY = Chart(title="Four in ten", subtitle="", spec=SPEC, findings=[Finding(
    measure="Slept apart", group="US adults", value=41, unit="percent", sd=None, n=2005, quote="41% slept apart.", title="Sleep", url="https://s.org",
    year=2023, level=2, kind="survey", full_text=True)])


class Scripted:
    model = "claude-sonnet-5-6"

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def __call__(self, user):
        self.sent.append(user)
        return Call(self.replies.pop(0), "end_turn", 1000, 100)


def lead():
    return Scripted(Lead(studies="cheating", words=[["cheat"]], views=["forgives", "leaves"]))


def written(**changes):
    return Written(**{"charts": [1], "direct": True, "headline": "About 15% have cheated.", "takeaway": "Most leave.", "gap": "Few admit it.", **changes})


def posts(leaves=8, forgives=4):
    def view(name, n):
        return {"view": name, "posts": n, "own": n, "reported": 0,
                "quotes": [{"quote": "I left.", "url": "https://r.com", "platform": "reddit", "date": None}] if n else []}
    return Result(name="sort_posts", args={}, rows=[view("forgives", forgives), view("leaves", leaves), view("neither", 0)], n=leaves + forgives,
                  unit="posts", source="Public posts. Not a survey.")


def go(write, question="How many people cheat?", charts=(CHEAT, AGES), studies=(), said=None, plan=None, studies_worker=None, **more):
    work = {"datasets": lambda q: (list(charts), "From saved datasets.", 0.01), "studies": studies_worker or (lambda q, words: (list(studies), "", 0.02)),
            "posts": lambda q, words, views: (said or posts(), 0.03)}
    return answer(question, lead=plan or lead(), write=write, **work, **more)


def test_an_answer_has_all_four_parts_and_adds_up_its_cost():
    write = Scripted(written())
    page = go(write)
    assert (page.headline, page.takeaway, page.gap) == ("About 15% have cheated.", "Most leave.", "Few admit it.")
    assert [c.title for c in page.charts] == ["Cheating held steady"] and page.left_out == ["How old they are"]
    assert [r["view"] for r in page.said.rows] == ["leaves", "forgives"]  # most posts first, empty views gone
    assert page.cost == pytest.approx(0.06 + 2 * (1000 * 2 + 100 * 10) / 1e6) and not page.problems
    assert "15%" in write.sent[0] and "I left." not in write.sent[0]  # it never reads a post


def test_the_writer_puts_the_charts_in_order():
    page = go(Scripted(written(charts=[2, 1, 2, 9])), charts=[CHEAT], studies=[STUDY])
    assert [c.title for c in page.charts] == ["Four in ten", "Cheating held steady"]


def test_what_a_study_found_is_told_to_the_writer():
    write = Scripted(written(headline="41% sleep apart."))
    page = go(write, charts=[], studies=[STUDY])
    assert "Slept apart, US adults: 41%" in write.sent[0] and page.headline == "41% sleep apart." and not page.problems


def test_a_number_no_chart_holds_goes_back_once():
    write = Scripted(written(headline="22% have cheated."), written())
    page = go(write)
    assert "22" in write.sent[1] and page.headline == "About 15% have cheated." and not page.problems


def test_a_number_can_be_rounded_but_a_count_cannot():
    often = CHEAT.model_copy(update={"facts": "None: 9.92. Five: 5.11. People: 243."})
    assert not go(Scripted(written(headline="About 10 times, against 5.")), charts=[often]).problems
    assert go(Scripted(written(headline="About 240 people."), written(headline="About 240 people.")), charts=[often]).problems


def test_no_count_is_made_when_too_many_posts_are_left_out():
    def unfair(question, words, views):
        raise NoFairCount("x")

    page = answer("When?", lead=lead(), write=Scripted(written()), datasets=lambda q: ([CHEAT], "", 0), studies=lambda q, words: ([], "", 0), posts=unfair)
    assert "under 18" in page.takeaway and page.said is None and not page.failed and page.charts


def test_a_number_from_a_chart_left_out_does_not_count():
    page = go(Scripted(written(headline="Average age is 48."), written(headline="Average age is 48.")))
    assert page.headline == "Cheating held steady" and page.problems  # code's own words


@pytest.mark.parametrize("bad", ["67% leave.", "8 percent leave.", "9 of 12 leave."])
def test_posts_are_counted_and_never_made_a_percentage(bad):
    page = go(Scripted(written(takeaway=bad), written(takeaway=bad)))
    assert page.takeaway == "Most common: leaves, in 8 of 12 posts." and page.problems


def test_a_bad_gap_is_left_out():
    page = go(Scripted(written(gap="A 30 point gap."), written(gap="A 30 point gap.")))
    assert page.gap == "" and page.headline == "About 15% have cheated."


def test_few_posts_give_one_line_and_no_gap():
    page = go(Scripted(written()), said=posts(leaves=MIN_POSTS - 2, forgives=1))
    assert page.gap == "" and page.said is None and "9 posts" in page.takeaway


def test_nothing_found_is_said_plainly_without_asking_the_writer():
    write = Scripted()
    page = go(write, charts=[], said=posts(1, 0))
    assert "can't answer" in page.headline and not write.sent and not page.charts


@pytest.mark.parametrize("name", ["headline", "takeaway", "gap"])
def test_a_text_with_no_words_goes_back_once(name):
    write = Scripted(written(**{name: "..."}), written())
    page = go(write)
    assert len(write.sent) == 2 and getattr(page, name) == getattr(written(), name)


def test_what_a_chart_measures_is_told_to_the_writer():
    write = Scripted(written())
    go(write, charts=[CHEAT.model_copy(update={"measures": "Ever cheated, along Survey year"})])
    assert "Ever cheated, along Survey year" in write.sent[0]


def test_a_finished_answer_is_reviewed_and_the_reviewed_page_is_shown():
    seen, told = [], []

    def review(page):
        seen.append(page.headline)
        return page.model_copy(update={"headline": "Better."}), ["a problem"]

    page = go(Scripted(written()), review=review, tell=told.append)
    assert seen == ["About 15% have cheated."] and page.headline == "Better." and told[-1] == "1 problem found"


def test_an_answer_with_nothing_in_it_is_not_reviewed():
    assert "can't answer" in go(Scripted(), charts=[], said=posts(1, 0), review=lambda page: 1 / 0).headline


def test_posts_alone_can_answer():
    page = go(Scripted(written(charts=[], headline="Most say they leave.", direct=False)), charts=[])
    assert page.headline == "Most say they leave." and page.said.n == 12 and page.gap == ""  # nothing to compare with


def test_when_no_chart_answers_it_the_page_says_so():
    page = go(Scripted(written(direct=False)))
    assert not page.direct


def test_a_worker_that_breaks_leaves_the_others_standing():
    def broken(question, words):
        raise RuntimeError("boom")

    page = go(Scripted(written()), studies_worker=broken)
    assert page.charts and page.failed and "studies" in page.failed[0] and "boom" not in page.failed[0]


def test_a_writer_that_is_down_leaves_the_charts():
    page = go(Scripted(None))
    assert page.headline == "Cheating held steady" and len(page.charts) == 2 and page.failed


def test_without_a_lead_the_question_itself_is_searched():
    asked = []
    page = go(Scripted(written()), plan=Scripted(None), studies_worker=lambda q, words: (asked.append(q) or [], "", 0))
    assert asked == ["How many people cheat?"] and page.charts and page.said is None


def test_sex_and_minors_is_the_one_thing_it_will_not_do():
    page = answer("How often do 15 year olds have sex?", lead=Scripted(), write=Scripted(), datasets=None, studies=None, posts=None)
    assert "under 18" in page.headline and not page.charts


def test_it_says_what_it_is_doing():
    told = []
    answer("How many people cheat?", lead=lead(), write=Scripted(written()), datasets=lambda q: ([CHEAT], "", 0), studies=lambda q, words: ([], "", 0),
           posts=lambda q, w, v: (posts(), 0), tell=told.append)
    assert len(told) == 5 and "1 chart from datasets" in told and "12 posts that answer" in told


# Saved answers

def test_the_same_question_again_shows_the_saved_answer(tmp_path):
    path = tmp_path / "answers.duckdb"
    assert saved("How many people cheat?", path) is None and recent(path) == []
    page = go(Scripted(written()))
    save(page, path)
    assert saved("  how many people CHEAT", path) == page and saved("Who cheats?", path) is None
    assert recent(path) == ["How many people cheat?"]


@pytest.mark.parametrize("page", [Page(question="a", headline="It can't answer."), Page(question="a", headline="b", charts=[CHEAT], failed=["The studies."])])
def test_an_empty_or_broken_answer_is_not_saved(tmp_path, page):
    save(page, tmp_path / "answers.duckdb")
    assert saved("a", tmp_path / "answers.duckdb") is None
