import json

import httpx
import numpy as np
import pandas as pd
import pytest

from relationship_explorer.extraction import Call
from relationship_explorer.library import Card, Column, Library, clean
from relationship_explorer.plots import (
    Drawn,
    Only,
    Plot,
    Plots,
    Titles,
    Verdict,
    Words,
    _is_age,
    _spread,
    data_charts,
    plot_it,
    title_fits,
)

N = 6000
LABELS = {"year": "Survey year", "age": "Age", "sex": "Sex", "cheated": "Had an affair", "happy": "Happiness of marriage",
          "partner_age": "Partner's age", "online": "Met online", "friends": "Met through friends", "w": "Weight",
          "teen": "Had sex as a teenager at 15"}


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    """A made-up survey where the answers are known: affairs go from 10% to 40%, and men have 10 points more."""
    rng = np.random.default_rng(1)
    year = rng.choice(np.arange(1990, 2021, 5), N)
    man = rng.random(N) < 0.5
    age = rng.integers(16, 80, N)
    frame = pd.DataFrame({
        "year": year, "age": age, "sex": np.where(man, 1, 2), "partner_age": age + rng.normal(0, 4, N),
        "cheated": np.where(rng.random(N) < 0.1 + (year - 1990) / 100 + 0.1 * man - 0.05, 1, 2),
        "happy": rng.choice([1, 2, 3], N, p=[0.6, 0.3, 0.1]), "online": rng.random(N) < 0.3, "friends": rng.random(N) < 0.5,
        "w": rng.uniform(0.999, 1.001, N), "teen": rng.choice([1, 2], N)})
    cleaned, columns = clean(frame, LABELS, {"sex": {1: "male", 2: "female"}, "cheated": {1: "yes", 2: "no"},
                                             "happy": {1: "very", 2: "pretty", 3: "not too"}, "teen": {1: "yes", 2: "no"}}, time="year")
    made = Library(tmp_path_factory.mktemp("data"), lambda texts: [[1.0, 0.0]] * len(texts))
    made.save(Card(slug="survey", title="Survey", publisher="Uni", url="https://a.org", who="one US adult", years="1990 to 2020",
                   rows=N, weight="w", time="year", checked=True, columns=columns), cleaned)
    return made


def plot(kind="line", x="year", y=("cheated",), yes=("yes",), by="", only=(), shows="People who had an affair", dataset="survey"):
    return Plot(dataset=dataset, kind=kind, x=x, y=list(y), yes=list(yes), by=by, only=list(only), shows=shows)


def rows(drawn, layer=0):
    return drawn.spec.get("data", drawn.spec.get("layer", [{}])[layer].get("data"))["values"]


def test_a_line_has_the_right_share_at_each_year_and_a_margin(library):
    drawn, _ = plot_it(plot(), library)
    points = rows(drawn)
    assert [p["x"] for p in points] == [1990, 1995, 2000, 2005, 2010, 2015, 2020]
    assert points[0]["y"] == pytest.approx(10, abs=3) and points[-1]["y"] == pytest.approx(40, abs=4)
    assert all(p["low"] < p["y"] < p["high"] for p in points) and drawn.change == 1
    assert "1990" in drawn.found and "95%" in drawn.note and drawn.people == N


def test_a_margin_of_error_is_the_textbook_one(library):
    drawn, _ = plot_it(plot(), library)
    p, frame = rows(drawn)[0], library.load(library.card("survey"), ["year"])
    n = (frame["year"] == 1990).sum()
    assert (p["high"] - p["low"]) / 2 == pytest.approx(196 * np.sqrt(p["y"] / 100 * (1 - p["y"] / 100) / n), rel=0.01)


def test_lines_by_group_are_named_at_their_end(library):
    drawn, _ = plot_it(plot(by="sex"), library)
    ends = {r["name"]: r["y"] for r in rows(drawn, 1) if r["x"] == 2020}
    assert ends["male"] - ends["female"] == pytest.approx(10, abs=6)
    assert {r["text"].split()[0] for r in rows(drawn, 3)} == {"male", "female"}


def test_several_yes_no_columns_make_several_lines(library):
    drawn, _ = plot_it(plot(y=["online", "friends"]), library)
    assert {r["name"] for r in rows(drawn)} == {"Met online", "Met through friends"}


def test_a_number_along_age_is_an_average_and_smooth(library):
    drawn, _ = plot_it(plot(x="age", y=["partner_age"], yes=[]), library)
    middle = [p for p in rows(drawn) if 40 < p["x"] < 60]
    assert all(p["y"] == pytest.approx(p["x"], abs=1.5) for p in middle) and "smoothed" in drawn.note


def test_a_scatter_plot_finds_the_link(library):
    drawn, _ = plot_it(plot("scatter", "age", ["partner_age"], []), library)
    assert len(rows(drawn)) == 1200 and "0.98" in drawn.found and "goes up" in drawn.found and "1,200 of them" in drawn.note


@pytest.mark.parametrize("kind", ["pie", "bars"])
def test_shares_of_answers(library, kind):
    drawn, _ = plot_it(plot(kind, "", ["happy"], []), library)
    shares = [r.get("share", r.get("value")) for r in rows(drawn)]
    assert shares == pytest.approx([60, 30, 10], abs=2.5) and sum(shares) == pytest.approx(100)


def test_bars_compare_groups_with_margins(library):
    drawn, _ = plot_it(plot("bars", "", by="sex"), library)
    assert [r["label"] for r in rows(drawn)] == ["male", "female"] and rows(drawn)[0]["low"] < rows(drawn)[0]["value"]


def test_bars_can_be_split_twice(library):
    drawn, _ = plot_it(plot("bars", "happy", by="sex"), library)
    assert {(r["label"], r["name"]) for r in rows(drawn)} == {(h, s) for h in ("very", "pretty", "not too") for s in ("male", "female")}
    assert drawn.found.startswith("very, male: ") and rows(drawn)[0]["low"] < rows(drawn)[0]["value"]


def test_several_questions_are_compared_between_groups(library):
    drawn, _ = plot_it(plot("bars", "", ["online", "friends"], by="sex"), library)
    assert [(r["label"], r["name"]) for r in rows(drawn)][:2] == [("Met online", "male"), ("Met online", "female")] and len(rows(drawn)) == 4


def test_bars_along_a_number_and_a_group_become_lines(library):
    assert plot_it(plot("bars", "year", by="sex"), library)[0].spec["layer"][0]["mark"]["type"] == "area"


def test_an_area_adds_up_to_100(library):
    totals = pd.DataFrame(rows(plot_it(plot("area", y=["happy"], yes=[]), library)[0])).groupby("x")["y"].sum()
    assert totals.to_numpy() == pytest.approx(100)


def test_a_histogram_marks_the_middle_person(library):
    drawn, _ = plot_it(plot("histogram", "age", [], []), library)
    assert sum(r["share"] for r in rows(drawn)) == pytest.approx(100, abs=1.5)
    assert rows(drawn, 1)[0]["from"] == pytest.approx(47.5, abs=2)


def test_each_heatmap_column_adds_up_to_100(library):
    totals = pd.DataFrame(rows(plot_it(plot("heatmap", "age", ["happy"], []), library)[0])).groupby("x")["share"].sum()
    assert totals.to_numpy() == pytest.approx(100)


def test_only_keeps_the_rows_asked_for(library):
    drawn, _ = plot_it(plot("pie", "", ["cheated"], [], only=[Only(column="sex", answers=["Male"])]), library)
    assert 2800 < drawn.people < 3200


def test_charts_about_sex_leave_out_anyone_under_18(library):
    everyone, adults = (plot_it(plot("histogram", "age", [], []), library, sexual)[0] for sexual in (False, True))
    assert adults.people < everyone.people and min(r["from"] for r in rows(adults)) >= 18
    with pytest.raises(ValueError, match="under 18"):
        plot_it(plot("pie", "", ["teen"], []), library, sexual=True)


@pytest.mark.parametrize("shows, drawn", [("How many had it, by sex", 1), ("How many had it, by age and sex", 1), ("Who had sex", 0),
                                          ("Who had sex, by sex", 0)])
def test_splitting_by_men_and_women_does_not_make_a_chart_sexual(library, shows, drawn):
    pick = Scripted(*[Plots(asks="a", columns="answer it", plots=[plot("pie", "", ["teen"], [], shows=shows)])] * 2)
    charts, _, _ = data_charts("Who drinks?", library, words=Scripted(Words(labels=["a"])), pick=pick, title=Scripted(Titles(titles=["T"])),
                               check=Scripted(None))
    assert len(charts) == drawn  # the column is about a 15 year old


@pytest.mark.parametrize("bad, reason", [
    ({"dataset": "nope"}, "no dataset"), ({"x": "height"}, "no column"), ({"x": "sex"}, "holds answers"), ({"yes": [], "by": "sex"}, "which to count"),
    ({"yes": ["maybe"]}, "no answer maybe"), ({"yes": ["yes", "no"], "by": "sex"}, "every answer"), ({"y": [], "x": ""}, "y is empty"), ({"kind": "scatter"}, "holds answers"),
    ({"kind": "scatter", "x": "year", "y": ["age"]}, "many different"), ({"kind": "scatter", "x": "age", "y": ["age"]}, "two different"),
    ({"kind": "pie", "y": ["age"]}, "holds numbers"), ({"y": ["online", "friends"], "by": "sex"}, "without it"),
    ({"kind": "bars", "x": "happy", "y": ["online", "friends"], "by": "sex"}, "several y"),
    ({"only": [Only(column="year", answers=["recent"])]}, "holds numbers"), ({"kind": "bars", "x": "happy", "by": "sex", "yes": []}, "which to count")])
def test_what_is_sent_back(library, bad, reason):
    with pytest.raises(ValueError, match=reason):
        plot_it(plot(**bad), library)


@pytest.mark.parametrize("asked, mark", [
    ({"yes": []}, "area"), ({"yes": ["yes", "no"]}, "area"), ({"kind": "bars", "x": "happy", "yes": []}, "bar"),
    ({"kind": "bars", "x": "", "by": "sex", "yes": []}, "bar"), ({"kind": "heatmap", "x": "age", "yes": []}, "rect"), ({"kind": "bars", "x": "cheated", "yes": []}, "bar")])
def test_counting_every_answer_shows_the_mix_instead(library, asked, mark):
    spec = plot_it(plot(**asked), library)[0].spec
    assert spec.get("mark", spec.get("layer", [{}])[0].get("mark"))["type"] == mark


def test_a_heatmap_says_every_share_it_found(library):
    assert "At age 20 to 29: very " in plot_it(plot("heatmap", "age", ["happy"], []), library)[0].found


def test_a_mix_between_two_groups_is_drawn_side_by_side(library):
    drawn, _ = plot_it(plot("heatmap", "sex", ["happy"], []), library)
    totals = pd.DataFrame(rows(drawn)).groupby("name")["value"].sum()
    assert list(totals.index) == ["female", "male"] and totals.to_numpy() == pytest.approx(100)
    assert drawn.spec["layer"][0]["mark"]["type"] == "bar" and "very, male: 6" in drawn.found


def test_a_column_is_found_by_its_label_and_a_lone_x_is_what_to_show(library):
    assert plot_it(plot(x="Survey Year", y=["CHEATED"]), library)[0].change == 1
    assert plot_it(plot("bars", "happy", [], [], by="sex"), library)[0].found.startswith("very, male")
    assert len(rows(plot_it(plot("bars", "happy", [], []), library)[0])) == 3 and "middle person" in plot_it(plot("bars", "", ["age"], []), library)[0].found


def world(tmp_path):
    frame = pd.DataFrame([{"country": c, "year": y, "rate": 1 + i + (y - 1990) / 10} for i, c in enumerate(
        [*(f"Land {n}" for n in range(20)), "World", "Europe (UN)", "Upper-middle-income countries"]) for y in range(1990, 2020)])
    frame = frame[~((frame["country"] == "Land 19") & (frame["year"] > 2000))]  # its last number is too old to compare
    cleaned, columns = clean(frame, {"country": "Country", "year": "Year", "rate": "Divorces per 1,000 people"})
    made = Library(tmp_path, lambda texts: [[1.0]] * len(texts))
    made.save(Card(slug="divorce", title="Divorce", publisher="OWID", url="https://a.org", who="one number per country and year",
                   years="1990 to 2019", rows=len(frame), columns=columns), cleaned)
    return made


def test_a_yes_or_no_by_country_becomes_the_share_of_countries(tmp_path):
    frame = pd.DataFrame([{"country": c, "year": y, "legal": "Legal" if y >= 1990 + i else "Not legal"} for i, c in enumerate(
        [*(f"Land {n}" for n in range(20)), "World"]) for y in range(1990, 2020)])
    cleaned, columns = clean(frame, {"country": "Country", "year": "Year", "legal": "Whether it is legal"})
    made = Library(tmp_path, lambda texts: [[1.0]] * len(texts))
    made.save(Card(slug="law", title="Law", publisher="OWID", url="https://a.org", who="one number per country and year", years="1990 to 2019",
                   rows=len(frame), columns=columns), cleaned)
    drawn, _ = plot_it(plot(y=["legal"], yes=["Legal"], by="country", dataset="law"), made)
    assert [round(r["y"]) for r in rows(drawn)][:3] == [5, 10, 15] and rows(drawn)[-1]["y"] == 100  # 20 lands, and World isn't one
    assert rows(drawn)[0]["low"] is None and "share of the 20 countries" in drawn.note


def test_line_names_stay_inside_the_chart():
    assert [round(y) for _, y in _spread([("a", 100), ("b", 100), ("c", 100)], 6, 100)] == [88, 94, 100]
    assert _spread([("a", 1), ("b", 50)], 6, 100) == [("a", 1), ("b", 50)]


def test_countries_are_ranked_by_their_latest_number(tmp_path):
    drawn, _ = plot_it(plot("bars", "", ["rate"], [], by="country", dataset="divorce"), world(tmp_path))
    assert [r["label"] for r in rows(drawn)][:2] == ["Land 18", "Land 17"] and len(rows(drawn)) == 12
    assert rows(drawn)[0]["value"] == pytest.approx(21.9) and "highest 12 of 19" in drawn.note and "2019" in drawn.note


def test_world_trends_name_countries_and_never_average_them(tmp_path):
    land = world(tmp_path)
    drawn, _ = plot_it(plot(y=["rate"], yes=[], by="country", dataset="divorce"), land)
    assert "World" in {r["name"] for r in rows(drawn)} and len({r["name"] for r in rows(drawn)}) == 6
    with pytest.raises(ValueError, match="by country"):
        plot_it(plot(y=["rate"], yes=[], dataset="divorce"), land)
    in_1999, _ = plot_it(plot("bars", "", ["rate"], [], by="country", only=[Only(column="year", answers=["1999"])], dataset="divorce"), land)
    assert rows(in_1999)[0]["label"] == "Land 19" and "1999" in in_1999.note


def test_published_yearly_numbers_are_drawn_as_they_are(tmp_path):
    frame = pd.DataFrame([{"country": c, "year": y, "rate": 5 - i + (y - 1990) / 10} for i, c in enumerate(["US", "UK", "France"])
                          for y in range(1990, 2020)])
    cleaned, columns = clean(frame, {"country": "Country", "year": "Year", "rate": "Divorces per 1,000 people"})
    world = Library(tmp_path, lambda texts: [[1.0]] * len(texts))
    world.save(Card(slug="divorce", title="Divorce", publisher="OWID", url="https://a.org", who="one number per country and year",
                    years="1990 to 2019", rows=90, columns=columns), cleaned)
    drawn, _ = plot_it(plot(y=["rate"], yes=[], by="country", only=[Only(column="country", answers=["US", "UK"])], dataset="divorce"), world)
    first = rows(drawn)[0]
    assert (first["y"], first["low"]) == (5, None) and {r["name"] for r in rows(drawn)} == {"US", "UK"} and drawn.note == ""


def test_a_year_with_a_mistake_in_it_is_left_out_and_named(tmp_path):
    rng = np.random.default_rng(2)
    year = rng.choice(np.arange(2000, 2021, 2), N)
    frame = pd.DataFrame({"year": year, "none": rng.random(N) < np.where(year == 2012, 0.02, np.where(year > 2016, 0.4, 0.2))})
    cleaned, columns = clean(frame, {"year": "Year", "none": "Had no sex"}, time="year")
    made = Library(tmp_path, lambda texts: [[1.0]] * len(texts))
    made.save(Card(slug="s", title="S", publisher="p", url="u", who="one adult", years="2000 to 2020", rows=N, columns=columns), cleaned)
    drawn, _ = plot_it(plot(y=["none"], dataset="s"), made)
    assert [p["x"] for p in rows(drawn)] == [*range(2000, 2012, 2), *range(2014, 2022, 2)]  # 2018 really changed, so it stays
    assert "Left out 2012" in drawn.note


@pytest.mark.parametrize("title, change, fits", [
    ("Affairs rose to 40%", 1, True), ("Affairs rose to 45%", 1, False), ("Affairs fell", 1, False), ("Affairs are rising", -1, False),
    ("Affairs rose, then fell", -1, True), ("Affairs rose", 0, False), ("Men have more affairs", None, True), ("", 1, False)])
def test_titles_stick_to_the_math(title, change, fits):
    assert title_fits(title, Drawn(spec={}, found="All: 10% at 1990, 40% at 2020.", people=99, change=change)) is fits


class Scripted:
    model = "local"

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def __call__(self, user):
        self.sent.append(user)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return Call(result=reply, stop_reason="end_turn", input_tokens=0, output_tokens=0)


def test_a_question_becomes_titled_charts(library):
    pick = Scripted(Plots(asks="affairs", columns="answer it", plots=[plot(), plot("pie", "", ["happy"], [], shows="How happy marriages are")]))
    title = Scripted(Titles(titles=["> Affairs are rising", "90% are thrilled"]))
    check = Scripted(Verdict(missing="nothing", answer=True))
    charts, answered, _ = data_charts("Do people cheat more now?", library, words=Scripted(Words(labels=["affairs"])), pick=pick, title=title, check=check)
    assert "Happiness of marriage" in check.sent[0] and "one US adult, 1990 to 2020" in check.sent[0]
    assert answered and [c.title for c in charts] == ["Affairs are rising", "How happy marriages are"]  # 90% was never found
    assert "Uni: Survey, 1990 to 2020. 6,000 people, weighted." in charts[0].source and "cheated (answers: yes | no" in pick.sent[0]
    assert "values" not in pick.sent[0] and json.loads(title.sent[0].split("\n")[2])["found"].startswith("All: ")
    assert json.loads(title.sent[0].split("\n")[2])["measures"] == "Had an affair, counting: yes, along Survey year"
    assert charts[0].measures == "Had an affair, counting: yes, along Survey year"


@pytest.mark.parametrize("verdict", [Verdict(missing="reasons", answer=False), httpx.ConnectError("down")])
def test_charts_that_miss_the_point_are_kept_but_send_the_scout_out(library, verdict):
    pick = Scripted(Plots(asks="reasons", columns="answer it", plots=[plot()]))
    charts, answered, _ = data_charts("Why do people cheat?", library, words=Scripted(Words(labels=["affairs"])), pick=pick,
                                      title=Scripted(Titles(titles=["T"])), check=Scripted(verdict))
    assert len(charts) == 1 and not answered


def test_the_same_lines_from_two_datasets_are_shown_once(tmp_path):
    land = world(tmp_path)
    old = land.card("divorce")
    frame = land.load(old, [c.name for c in old.columns])
    land.save(old.model_copy(update={"slug": "newer"}), frame[frame["year"] > 2000])
    plots = [plot(y=["rate"], yes=[], by="country", dataset=name) for name in ("divorce", "newer")]
    pick = Scripted(Plots(asks="a", columns="are nearby", plots=plots))
    assert len(data_charts("Divorce?", land, words=Scripted(None), pick=pick, title=Scripted(None))[0]) == 1


def test_a_plot_that_cant_be_drawn_goes_back_once(library):
    pick = Scripted(Plots(asks="affairs", columns="answer it", plots=[plot(x="height"), plot()]), Plots(asks="affairs", columns="answer it", plots=[plot(x="age")]))
    charts, _, _ = data_charts("Do people cheat?", library, words=Scripted(Words(labels=["affairs"])), pick=pick, title=Scripted(Titles(titles=["One", "Two"])),
                               check=Scripted(None))
    assert len(charts) == 2 and "no column height" in pick.sent[1]


@pytest.mark.parametrize("reply", [httpx.ConnectError("down"), None, Plots(asks="affairs", columns="are unrelated", plots=[plot()])])
def test_nothing_to_draw_is_not_an_answer(library, reply):
    assert data_charts("q", library, words=Scripted(Words(labels=["affairs"])), pick=Scripted(reply))[:2] == ([], False)


def test_a_question_about_minors_and_sex_gets_nothing(library):
    pick = Scripted()
    assert data_charts("How often do 15 year olds have sex?", library, words=Scripted(Words(labels=["affairs"])), pick=pick)[0] == [] and pick.sent == []


def test_a_question_about_parents_is_answered(library):
    words = Scripted(Words(labels=["affairs"]))
    data_charts("Do couples with kids have less sex?", library, words=words, pick=Scripted(None), title=Scripted(), check=Scripted())
    assert len(words.sent) == 1


@pytest.mark.parametrize("label, age", [("Age:", True), ("Age in years", True), ("Age at first sex", False), ("Partner's age", False)])
def test_which_columns_are_the_persons_own_age(label, age):
    assert _is_age(Column(name="a", label=label, kind="number", people=9)) is age
