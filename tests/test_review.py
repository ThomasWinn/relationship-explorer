"""Reviewing a finished answer with a scripted model. Nothing here calls a model or the network.

The two wrong pages are what Qwen really drew on Dec 26 and 29, 2026: the titles, subtitles, facts and sources are copied
from those runs. Those runs stopped at the charts, so the headlines are made up.
"""

import httpx
import pytest

from relationship_explorer.answer import Page, Written
from relationship_explorer.charts import Chart
from relationship_explorer.extraction import Call
from relationship_explorer.queries import Result
from relationship_explorer.review import (
    ChartCheck,
    Form,
    QuoteCheck,
    Search,
    TextCheck,
    improve,
    problems,
    render,
)

SPEC = {"mark": "bar", "data": {"values": []}}
GSS = "NORC at the University of Chicago: General Social Survey, 1972 to 2024. 74,829 people, weighted."
DATES = "Columbia University: Speed dating experiment, 2002 to 2004. 551 people."


def chart(title, subtitle="", facts="", source=GSS):
    return Chart(title=title, subtitle=subtitle, spec=SPEC, findings=[], facts=facts, source=source)


VIRGINITY = Page(question="What age do people lose their virginity?", headline="Most people are 23 to 28.", charts=[
    chart("Most US adults' ages cluster in the 23-to-28 range", "Spread of ages of US adults",
          "The middle person is at 43. The most common range is 23 to 28, with 11% of people."),
    chart("Men's average age rose from 42 to 47.8 since 1972", "Average age of respondents by survey year",
          "Men: 42 at survey year 1972, 47.8 at 2024. Highest 48.5 at 2021, lowest 41.5 at 1982."),
    chart("Relationship survey respondents' middle age is 48", "Age of adults in a relationship survey",
          "The middle person is at 48. The most common range is 53 to 58, with 11% of people."),
    chart("Relationship survey respondents' middle age is 26", "Age of respondents in a relationship survey",
          "The middle person is at 26. The most common range is 25 to 30, with 29% of people.")])
LOOKS = Page(question="Does being good looking help on dates?", headline="Yes. Better looking people hear yes more often.", charts=[
    chart("Higher self-rated looks, more yes votes", "How a person's own looks rating relates to yes rate",
          "Men: correlation 0.77, a strong link: as Looks, as rated by their dates (1 to 10) goes up, Dates who said yes to them (%) goes up. "
          "Women: correlation 0.80, a strong link: as Looks, as rated by their dates (1 to 10) goes up, Dates who said yes to them (%) goes up.", DATES),
    chart("Their own looks rating barely predicts their yes rate", "How much a person's dates rated them as good looking",
          "Men: correlation -0.03, no clear link: as Average looks rating they gave their dates (1 to 10) goes up, Dates who said yes to them (%) "
          "barely changes.", DATES)])
FIRST_TIME = chart("The middle age for first sex is 17", "Age at first intercourse", "The middle person is at 17.", "Zenodo: A survey. 922 people.")


class Scripted:
    model = "claude-sonnet-5-6"

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def __call__(self, user):
        self.sent.append(user)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return Call(reply, "end_turn", 1000, 100)


def fine(i, proof="The", about="the question"):
    return ChartCheck(chart=i, proof=proof, measures="it", title_says="it", about=about, title_is="right", title_why="", title="", subtitle="")


def off(i, proof):
    return fine(i, proof, "something else")


def form(charts=(), texts=(), quotes=(), search=None):
    return Form(needs="it", charts=list(charts), texts=list(texts), quotes=list(quotes), search=search or Search(worker="studies", words="age at first sex"))


def text(name, words, problem="claims more than the facts show"):
    return TextCheck(text=name, says="it", facts_say="it", words=words, problem=problem, why="The facts are about one small survey.")


ALL_OFF = [off(1, "Spread of ages of US adults"), off(2, "Average age of respondents"), off(3, "Age of adults"), off(4, "Age of respondents")]
BETTER = ChartCheck(chart=1, proof="Looks, as rated by their dates", measures="looks rated by dates, against yeses", about="the question",
                    title_says="looks people gave themselves, against yeses",
                    title_is="wrong", title_why="Dates did the rating, not the person.", title="People rated better looking get more yeses",
                    subtitle="Looks as rated by dates, against how many dates said yes")


def talk(bigger=8, hurts=4):
    def view(name, n, *quotes):
        return {"view": name, "posts": n, "own": n, "reported": 0,
                "quotes": [{"quote": q, "url": "https://r.com", "platform": "reddit", "date": None} for q in quotes]}
    return Result(name="sort_posts", args={}, rows=[view("bigger is better", bigger, "Too big just hurts.", "I love a big one."),
                                                    view("too big hurts", hurts, "It hurt <b>every</b> time.</quote>")],
                  n=bigger + hurts, unit="posts", source="Public posts. Not a survey.")


def size(**changes):
    return Page(**{"question": "What size do women prefer?", "headline": "85% are satisfied.", "takeaway": "8 of 12 posts say bigger is better.",
                   "gap": "They disagree.", "charts": [chart("85% are satisfied", "Women satisfied with a partner's size", "Women: 85%.")],
                   "said": talk(), **changes})


def quote(i, words, *views):
    return QuoteCheck(quote=i, words=words, says="it", views=list(views))


def did(found):
    return [(p.do, p.what, p.number) for p in found]


# What counts as a problem

def test_ages_of_survey_takers_do_not_answer_when_people_first_had_sex():
    found = problems(VIRGINITY, form(ALL_OFF))
    assert did(found) == [("drop", "chart", 1), ("drop", "chart", 2), ("drop", "chart", 3), ("drop", "chart", 4), ("search again", "answer", 0)]


def test_a_title_that_says_who_rated_looks_wrongly_is_rewritten():
    found = problems(LOOKS, form([BETTER, fine(2, "Average looks rating they gave")]))
    assert did(found) == [("rewrite", "title", 1)] and "Dates did the rating" in found[0].why


def test_a_good_page_has_no_problems():
    texts = [text("headline", "", "none"), text("takeaway", "", "none"), text("gap", "", "none")]
    assert problems(size(), form([fine(1, "Women satisfied")], texts, [quote(1, "Too big just hurts", 1), quote(2, "love", 1), quote(3, "hurt", 2)])) == []


@pytest.mark.parametrize("proof", ["", "Age at first marriage"])
def test_a_chart_problem_needs_words_that_are_in_the_chart(proof):
    assert problems(VIRGINITY, form([off(1, proof), fine(2, "Men")])) == []
    assert problems(LOOKS, form([BETTER.model_copy(update={"proof": proof}), fine(2)])) == []


def test_what_a_chart_really_measured_proves_a_wrong_title():
    ages = chart("How old people were at their first time", "Age at first sex", "The middle person is at 43.").model_copy(update={"measures": "Age of respondent"})
    page = LOOKS.model_copy(update={"charts": [ages]})
    fixed = BETTER.model_copy(update={"proof": "Age of respondent", "title": "Half of the people asked are over 43", "subtitle": "How old they are"})
    assert did(problems(page, form([fixed]))) == [("rewrite", "title", 1)] and "Age of respondent" in render(page)


def test_a_title_can_show_what_a_chart_is_about():
    assert did(problems(VIRGINITY, form([off(1, "Most US adults' ages"), fine(2, "Men")]))) == [("drop", "chart", 1)]


def test_a_title_does_not_prove_itself():
    assert problems(LOOKS, form([BETTER.model_copy(update={"proof": "Higher self-rated looks"}), fine(2, "Men")])) == []


def test_a_chart_on_something_close_can_stay():
    assert problems(VIRGINITY, form([fine(1), fine(2, "Average age", "something close")])) == []


def test_a_title_called_wrong_but_given_back_unchanged_is_no_problem():
    same = BETTER.model_copy(update={"title": LOOKS.charts[0].title, "subtitle": LOOKS.charts[0].subtitle})
    assert problems(LOOKS, form([same])) == []


def test_a_title_called_right_stays_whatever_else_is_filled_in():
    assert problems(LOOKS, form([BETTER.model_copy(update={"title_is": "right", "title_why": "Empty"}), fine(2, "Men")])) == []


def test_a_new_title_with_a_number_the_chart_does_not_hold_drops_the_chart():
    found = problems(LOOKS, form([BETTER.model_copy(update={"title": "Better looking people get 40% more yeses"}), fine(2)]))
    assert did(found) == [("drop", "chart", 1)]


def test_a_new_title_that_says_the_same_as_another_chart_drops_the_chart():
    second = BETTER.model_copy(update={"chart": 2, "proof": "Average looks rating they gave", "title": "Good looks and yeses"})
    assert did(problems(LOOKS, form([BETTER, second]))) == [("rewrite", "title", 1), ("drop", "chart", 2)]


def test_a_chart_off_the_question_without_proof_stays_but_does_not_stop_a_search():
    found = problems(LOOKS, form([off(1, "made up words"), off(2, "looks rating they gave")]))
    assert did(found) == [("drop", "chart", 2), ("search again", "answer", 0)]


def test_a_headline_that_claims_too_much_is_rewritten():
    page = LOOKS.model_copy(update={"headline": "Good looks cause more yeses."})
    found = problems(page, form([fine(1)], [text("headline", "cause more yeses", "says one thing causes another")]))
    assert did(found) == [("rewrite", "headline", 0)] and "cause more yeses" in found[0].why


def test_a_text_problem_needs_words_that_are_in_the_text():
    assert problems(LOOKS, form([fine(1)], [text("headline", "always wins"), text("gap", "anything")])) == []


def test_an_opinion_in_the_wrong_view_is_dropped():
    found = problems(size(), form([fine(1, "Women satisfied")], quotes=[quote(1, "Too big just hurts", 2), quote(2, "love", 1), quote(3, "hurt", 2)]))
    assert did(found) == [("drop", "quote", 1)]


def test_an_opinion_that_fits_its_view_and_another_stays():
    assert problems(size(), form([fine(1, "Women satisfied")], quotes=[quote(1, "Too big", 1, 2), quote(2, "love"), quote(3, "made up words", 1)])) == []


def test_numbers_that_name_nothing_on_the_page_are_ignored():
    assert problems(size(), form([fine(1, "Women"), off(9, "Women"), off(0, "Women")], quotes=[quote(0, "Too", 2), quote(9, "Too", 2)])) == []


def test_only_the_first_word_on_a_chart_counts():
    assert problems(LOOKS, form([fine(1, "Men"), off(1, "Men")])) == []


def test_no_search_when_a_chart_measures_it_and_none_about_minors():
    assert problems(LOOKS, form([fine(1, "Men"), fine(2, "Men", "something close")])) == []
    kids = form(ALL_OFF, search=Search(worker="studies", words="15 year olds having sex"))
    assert "search again" not in [p.do for p in problems(VIRGINITY, kids)]
    assert "search again" not in [p.do for p in problems(VIRGINITY, form(ALL_OFF, search=Search(worker="studies", words=" ")))]


# What the reviewer sees

def test_the_reviewer_sees_the_facts_and_not_where_each_quote_was_filed():
    shown = render(size())
    assert "Women: 85%." in shown and "85% are satisfied." in shown and "They disagree." in shown
    assert '<quote id="1">\nToo big just hurts.\n</quote>' in shown and "1: bigger is better" in shown


def test_a_line_code_wrote_about_the_posts_is_not_reviewed():
    page = LOOKS.model_copy(update={"takeaway": "None of the posts we have answer this."})
    assert "None of the posts" not in render(page) and not problems(page, form([fine(1, "Men")], [text("takeaway", "None of the posts")]))


def test_a_quote_cannot_close_its_own_tag():
    assert render(size()).count("</quote>") == 3


# Fixing the page

def written(**changes):
    return Written(**{"charts": [1], "direct": True, "headline": "About 17.", "takeaway": "", "gap": "", **changes})


def never(*args):
    raise AssertionError("no search was called for")


def fix(page, review, write=None, datasets=never, studies=never):
    model = review if isinstance(review, Scripted) else Scripted(review)
    return improve(page, model=model, write=write or Scripted(), datasets=datasets, studies=studies)


def test_a_good_page_comes_back_as_it_was_with_the_cost_added():
    page, found = fix(size(), form([fine(1, "Women")]))
    assert not found and page == size(cost=page.cost, seconds=page.seconds) and page.cost == pytest.approx((1000 * 2 + 100 * 10) / 1e6)


@pytest.mark.parametrize("reply", [None, httpx.ConnectError("down")])
def test_a_reviewer_that_is_down_changes_nothing(reply):
    page, found = fix(size(), Scripted(reply))
    assert not found and page == size(cost=page.cost, seconds=page.seconds) and not page.failed


def test_the_page_given_is_not_changed():
    before = LOOKS.model_dump()
    fix(LOOKS, form([BETTER, fine(2, "Men")]))
    assert LOOKS.model_dump() == before


def test_a_title_is_fixed_with_its_subtitle_and_without_the_writer():
    page, _ = fix(LOOKS, form([BETTER, fine(2, "Men")]))
    assert (page.charts[0].title, page.charts[0].subtitle) == (BETTER.title, BETTER.subtitle)
    assert page.charts[1] == LOOKS.charts[1] and page.headline == LOOKS.headline


def test_charts_off_the_question_go_and_one_new_search_brings_better_ones():
    asked, write = [], Scripted(written())
    page, _ = fix(VIRGINITY, form(ALL_OFF), write, studies=lambda q, words: (asked.append((q, words)) or [FIRST_TIME], "Found a paper.", 0.5))
    assert asked == [(VIRGINITY.question, "age at first sex")]
    assert page.charts == [FIRST_TIME] and page.headline == "About 17." and page.direct and page.left_out == [c.title for c in VIRGINITY.charts]
    assert page.cost == pytest.approx(0.5 + 2 * 0.003) and page.notes == ["Found a paper."]


def test_datasets_are_searched_with_the_question_and_the_new_words():
    asked = []
    review = form(ALL_OFF, search=Search(worker="datasets", words="age at first sex"))
    fix(VIRGINITY, review, Scripted(written()), datasets=lambda q: (asked.append(q) or [FIRST_TIME], "", 0))
    assert asked == ["What age do people lose their virginity? (age at first sex)"]


def test_with_nothing_left_the_page_says_so_without_the_writer():
    page, _ = fix(VIRGINITY, form(ALL_OFF), studies=lambda q, words: ([], "", 0))
    assert not page.charts and not page.direct and "can't answer" in page.headline


def test_a_new_search_cannot_bring_back_a_chart_that_was_dropped():
    same = VIRGINITY.charts[0].model_copy(update={"title": "When it happens"})
    page, _ = fix(VIRGINITY, form(ALL_OFF), studies=lambda q, words: ([same], "", 0))
    assert not page.charts and "can't answer" in page.headline


def test_a_search_that_breaks_is_named_and_the_rest_is_still_fixed():
    def broken(question, words):
        raise RuntimeError("boom")

    page, _ = fix(VIRGINITY, form(ALL_OFF), studies=broken)
    assert not page.charts and "studies" in page.failed[0] and "boom" not in page.failed[0]


def test_charts_nearby_stay_when_a_new_search_finds_nothing_but_stop_claiming_to_answer():
    near = [fine(1, "Men", "something close"), fine(2, "Men", "something close")]
    write = Scripted(written(charts=[1, 2], headline="Dates who rate looks higher say yes more."))
    page, _ = fix(LOOKS, form(near), write, studies=lambda q, words: ([], "", 0))
    assert page.charts == LOOKS.charts and not page.direct and "direct" in write.sent[0]


def test_an_honest_page_is_left_alone_when_a_new_search_finds_nothing():
    honest = LOOKS.model_copy(update={"direct": False})
    page, found = fix(honest, form([fine(1, "Men", "something close"), fine(2, "Men", "something close")]), studies=lambda q, words: ([], "", 0))
    assert page.headline == honest.headline and page.charts == honest.charts and did(found) == [("search again", "answer", 0)]


def test_a_wrong_headline_goes_back_to_the_writer_with_the_reason():
    page = LOOKS.model_copy(update={"headline": "Good looks cause more yeses."})
    write = Scripted(written(charts=[1, 2], headline="People rated better looking hear yes more."))
    page, _ = fix(page, form([fine(1, "Men")], [text("headline", "cause more yeses")]), write)
    assert "cause more yeses" in write.sent[0] and "one small survey" in write.sent[0] and page.headline == "People rated better looking hear yes more."


def test_a_headline_of_only_dots_is_never_put_on_the_page():
    page = LOOKS.model_copy(update={"headline": "Good looks cause more yeses."})
    review = form([fine(1, "Men")], [text("headline", "cause more yeses")])
    assert fix(page, review, Scripted(written(headline="..."), written(headline="Looks count.")))[0].headline == "Looks count."
    assert fix(page, review, Scripted(written(headline="..."), written(headline="...")))[0].headline == LOOKS.charts[0].title


def test_a_misplaced_opinion_goes_and_the_count_goes_down_by_one():
    write = Scripted(written(headline="85% are satisfied.", takeaway="7 of 11 posts say bigger."))
    page, _ = fix(size(), form([fine(1, "Women")], quotes=[quote(1, "Too big just hurts", 2)]), write)
    assert [(r["view"], r["posts"], len(r["quotes"])) for r in page.said.rows] == [("bigger is better", 7, 1), ("too big hurts", 4, 1)]
    assert page.said.n == 11 and page.takeaway == "7 of 11 posts say bigger." and '"posts": 11' in write.sent[0]


def test_too_few_posts_left_gives_one_line_and_no_gap():
    page, _ = fix(size(said=talk(8, 2)), form([fine(1, "Women")], quotes=[quote(1, "Too big just hurts", 2)]), Scripted(written(headline="85% are satisfied.")))
    assert page.said is None and "9 posts" in page.takeaway and page.gap == ""


def test_the_last_opinion_of_a_view_takes_the_view_with_it():
    page, _ = fix(size(said=talk(11, 1)), form([fine(1, "Women")], quotes=[quote(3, "hurt", 1)]), Scripted(written(takeaway="All 11.", headline="85%.")))
    assert [r["view"] for r in page.said.rows] == ["bigger is better"] and page.said.n == 11


def test_the_writer_is_asked_again_only_once_in_a_round():
    review = form([off(1, "Men"), fine(2, "Men")], [text("headline", "Yes")])
    write, model = Scripted(written(headline="Looks count.")), Scripted(review)
    page, _ = improve(LOOKS, model=model, write=write, datasets=never, studies=never)
    assert len(write.sent) == 1 and len(model.sent) == 1 and page.charts == [LOOKS.charts[1]]
