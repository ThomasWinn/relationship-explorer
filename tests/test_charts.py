"""Checking chart designs and filling them in. The numbers always come from the findings."""

import json
import re

import httpx
import pytest

from relationship_explorer.charts import (
    COLORS,
    SKILL,
    Design,
    Designs,
    Row,
    at_least,
    draw,
    fill,
    plain_bars,
    source_line,
)
from relationship_explorer.extraction import Call
from relationship_explorer.research import Finding


def finding(value, unit="percent", measure="Sleep apart", group="Adults", n=2000, sd=None, **changes):
    return Finding(**{"measure": measure, "group": group, "value": value, "unit": unit, "sd": sd, "n": n,
                      "quote": f"It was {value} in all.", "title": "A study", "url": "https://doi.org/10.1/a",
                      "year": 2015, "level": 1, "kind": "peer-reviewed paper", "full_text": True} | changes)


FOUND = {"r1f1": finding(72, group="Men"), "r1f2": finding(66), "r1f3": finding(5.17, "inches", sd=0.65, n=692),
         "r1f4": finding(6.3, "inches", n=60), "r1f5": finding(45, "people", n=50), "r1f6": finding(5.0, "inches", sd=0.1)}
BARS = {"mark": "bar", "encoding": {"x": {"field": "value", "type": "quantitative"},
                                    "y": {"field": "label", "type": "nominal", "sort": None}}}


def design(spec=BARS, form="bars", ids=("r1f1", "r1f2"), labels=("Men", "Women"), title="Men mind less", **changes):
    return Design(**{"title": title, "subtitle": "", "form": form, "spec": spec if isinstance(spec, str) else json.dumps(spec) if spec else "",
                     "rows": [Row(id=i, label=label, group="") for i, label in zip(ids, labels)]} | changes)


def edited(**encoding):
    return BARS | {"encoding": BARS["encoding"] | encoding}


def test_code_fills_in_the_values():
    chart = fill(design(), FOUND)
    assert chart.spec["data"]["values"] == [{"label": "Men", "group": "", "value": 72, "text": "72%"},
                                            {"label": "Women", "group": "", "value": 66, "text": "66%"}]
    assert [f.value for f in chart.findings] == [72, 66] and not chart.plain


@pytest.mark.parametrize("unit, value, text", [
    ("inches", 6.3, "6.3 inches"), ("dollars", 1200, "$1,200"), ("points", 5.64, "5.64 points"), ("people", 45, "45 people"),
    ("per 1,000 people", 2.4, "2.4 per 1,000"), ("percent", 72.4, "72.4%"), ("percent", 56.04, "56%")])
def test_values_are_written_with_their_unit(unit, value, text):
    chart = fill(design(ids=["a"], labels=["All"]), {"a": finding(value, unit)})
    assert chart.spec["data"]["values"][0]["text"] == text


CURVE = {"layer": [{"transform": [{"filter": {"field": "kind", "equal": "curve"}}], "mark": "area", "encoding": {
    "x": {"field": "x", "type": "quantitative"}, "y": {"field": "height", "type": "quantitative"}}}]}


def test_a_curve_is_drawn_from_an_average_and_its_spread():
    chart = fill(design(CURVE, "curve", ["r1f3", "r1f4"], ["Average man", "Women's pick"], title="A rare size"), FOUND)
    points = chart.spec["data"]["values"]
    marks = [p for p in points if p["kind"] == "mark"]
    assert [(m["label"], m["x"], m["text"]) for m in marks] == [
        ("Average man", 5.17, "5.17 inches"), ("Women's pick", 6.3, "6.3 inches, above 96 in 100")]
    curve = [p for p in points if p["kind"] == "curve"]
    assert max(curve, key=lambda p: p["height"])["x"] == pytest.approx(5.17, abs=0.05)
    assert {p["side"] for p in curve} == {"below", "above"} and "not from each person" in chart.note


@pytest.mark.parametrize("ids", [["r1f4", "r1f3"], ["r1f6", "r1f4"], ["r1f3", "r1f1"]])
def test_a_curve_needs_a_real_spread_and_one_unit(ids):
    with pytest.raises(ValueError):
        fill(design(CURVE, "curve", ids, title="A curve"), FOUND)


PEOPLE = {"mark": {"type": "point", "shape": "person", "filled": True}, "encoding": {
    "x": {"field": "column", "type": "ordinal", "axis": None}, "y": {"field": "row", "type": "ordinal", "axis": None},
    "color": {"field": "label", "type": "nominal"}}}


@pytest.mark.parametrize("found, size, yes", [("r1f5", 50, 45), ("r1f1", 100, 72)])
def test_people_are_counted_out_one_by_one(found, size, yes):
    chart = fill(design(PEOPLE, "people", [found], ["Said width"], title="Width wins"), FOUND)
    people = chart.spec["data"]["values"]
    assert len(people) == size and sum(p["label"] == "Said width" for p in people) == yes
    assert chart.spec["mark"]["shape"].startswith("M")


@pytest.mark.parametrize("ids", [["r1f1", "r1f2"], ["r1f4"], ["big"]])
def test_people_need_one_share_or_a_small_count(ids):
    with pytest.raises(ValueError):
        fill(design(PEOPLE, "people", ids, title="People"), FOUND | {"big": finding(400, "people", n=1000)})


@pytest.mark.parametrize("changes, reason", [
    ({"spec": BARS | {"data": {"values": [{"value": 99}]}}}, "data"),
    ({"spec": BARS | {"params": [{"name": "a", "expr": "1"}]}}, "params"),
    ({"spec": BARS | {"transform": [{"calculate": "datum.value * 2", "as": "value"}]}}, "transform"),
    ({"spec": BARS | {"transform": [{"filter": "datum.value > 1"}]}}, "transform"),
    ({"spec": BARS | {"mark": "image"}}, "image"),
    ({"spec": BARS | {"config": {"background": "red"}}}, "config"),
    ({"spec": edited(href={"field": "label"})}, "href"),
    ({"spec": edited(x={"field": "value", "type": "quantitative", "axis": {"labelExpr": "'9%'"}})}, "labelExpr"),
    ({"spec": edited(x={"datum": 99, "type": "quantitative"})}, "datum"),
    ({"spec": edited(x={"field": "value", "aggregate": "sum", "type": "quantitative"})}, "aggregate"),
    ({"spec": edited(x={"field": "price", "type": "quantitative"})}, "price"),
    ({"spec": edited(x={"field": "value", "type": "quantitativ"})}, "quantitativ"),
    ({"spec": edited(color={"value": "#ff0000"})}, "#ff0000"),
    ({"spec": edited(text={"value": "85%"})}, "85"),
    ({"spec": edited(x={"field": "value", "type": "quantitative", "scale": {"zero": False}})}, "0"),
    ({"spec": edited(x={"field": "value", "type": "quantitative", "scale": {"domain": [60, 80]}})}, "0"),
    ({"spec": {"mark": "bar", "encoding": {"y": {"field": "label", "type": "nominal"}}}}, "value"),
    ({"spec": "{not json"}, "JSON"),
    ({"title": "85% of men"}, "85"), ({"subtitle": "Of 3,000 adults"}, "3,000"), ({"labels": ["Men", "In 1999"]}, "1999"),
    ({"ids": ["r1f1", "r9f9"]}, "r9f9"), ({"ids": ["r1f1", "r1f4"]}, "unit"), ({"ids": [], "labels": []}, "finding")])
def test_what_is_sent_back(changes, reason):
    with pytest.raises(ValueError, match=reason.replace("(", r"\(")):
        fill(design(**changes), FOUND)


def test_numbers_from_the_findings_are_fine_in_words():
    chart = fill(design(title="72% of men don't mind", subtitle="2,000 adults, 2015"), FOUND)
    assert chart.title == "72% of men don't mind"


def test_colors_are_named():
    spec = edited(color={"field": "label", "type": "nominal", "scale": {"range": ["blue", "orange"]}})
    chart = fill(design(spec | {"mark": {"type": "bar", "color": "gray"}}), FOUND)
    assert chart.spec["encoding"]["color"]["scale"]["range"] == [COLORS["blue"], COLORS["orange"]]
    assert chart.spec["mark"]["color"] == COLORS["gray"]


def test_plain_bars_always_draw():
    chart = plain_bars("Apart", [FOUND["r1f1"], FOUND["r1f2"]])
    assert chart.plain and [v["value"] for v in chart.spec["layer"][0].get("data", chart.spec["data"])["values"]] == [72, 66]


@pytest.mark.parametrize("changes, line", [
    ({}, "A study, 2015. Peer-reviewed paper, 2,000 people."),
    ({"full_text": False, "n": None}, "A study, 2015. Peer-reviewed paper, abstract only, sample size not stated."),
    ({"level": 4, "kind": "news or blog", "year": None}, "A study. News or blog, 2,000 people.")])
def test_the_line_under_a_chart(changes, line):
    assert source_line(finding(5, **changes)) == line


# The skill's own examples, and the step that asks a model for designs

EXAMPLES = [json.loads(block) for block in re.findall(r"```json\n(.*?)```", SKILL.read_text(), re.DOTALL)]
IN_EXAMPLES = {"r1f1": finding(84), "r1f2": finding(70), "r1f3": finding(53), "r1f4": finding(40),
               "r1f5": finding(5.17, "inches", sd=0.65), "r1f6": finding(6.3, "inches"), "r1f7": finding(45, "people", n=50)}


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda e: e["title"])
def test_every_example_in_the_skill_works(example):
    assert not fill(Design(**example | {"spec": json.dumps(example["spec"])}), IN_EXAMPLES).plain


def test_the_skill_shows_every_form():
    assert {e["form"] for e in EXAMPLES} == {"bars", "pairs", "dots", "curve", "people"}


class Scripted:
    model = "claude-sonnet-5-6"

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def __call__(self, user):
        self.sent.append(user)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return Call(result=reply and Designs(points=[], charts=reply), stop_reason="end_turn", input_tokens=1_000_000)


GOOD, BAD = design(), design({"mark": "image"}, title="Broken", ids=["r1f4"], labels=["All"])
FIXED = design(title="Fixed", ids=["r1f4"], labels=["All"])


def test_designs_become_charts():
    model = Scripted([GOOD])
    charts, cost = draw("Do they mind?", FOUND, model)
    assert [c.title for c in charts] == ["Men mind less"] and cost == pytest.approx(2.0)
    assert "Do they mind?" in model.sent[0] and '"r1f1"' in model.sent[0]


def test_only_a_bad_design_is_redone_with_the_reason():
    model = Scripted([GOOD, BAD], [FIXED])
    assert [c.title for c in draw("q", FOUND, model)[0]] == ["Men mind less", "Fixed"]
    assert len(model.sent) == 2 and "image" in model.sent[1] and "Men mind less" not in model.sent[1]


def test_a_second_failure_gives_plain_bars_in_its_place():
    charts, _ = draw("q", FOUND, Scripted([BAD, GOOD], [BAD]))
    assert [(c.title, c.plain) for c in charts] == [("Broken", True), ("Men mind less", False)]


def test_plain_bars_never_repeat_a_wrong_number_or_mix_units():
    wrong = design({"mark": "image"}, title="99% of men", ids=["r1f1", "r1f4", "r9f9"], labels=["a", "b", "c"])
    [chart] = draw("q", FOUND, Scripted([wrong], [wrong]))[0]
    assert chart.title == "Sleep apart" and [f.unit for f in chart.findings] == ["percent"]


@pytest.mark.parametrize("reply", [httpx.ConnectError("down"), None])
def test_a_model_that_is_down_gives_one_plain_chart_per_unit(reply):
    charts, _ = draw("q", FOUND, Scripted(reply))
    assert all(c.plain for c in charts) and [c.findings[0].unit for c in charts] == ["percent", "inches"]


def test_no_findings_means_no_call():
    model = Scripted()
    assert draw("q", {}, model) == ([], 0) and model.sent == []


def test_five_charts_at_most():
    many = {f"r1f{i}": finding(i) for i in range(8)}
    assert len(draw("q", many, Scripted([design(title="A point", ids=[i], labels=["All"]) for i in many]))[0]) == 5


PAIRS = [Row(id=i, label=label, group=g) for i, label, g in
         (("r1f1", "Sure", "No prenup"), ("r1f2", "Sure", "Prenup"), ("r1f3", "Happy", "No prenup"), ("r1f4", "Happy", "Prenup"))]


@pytest.mark.parametrize("spec", ["", "...", "pairs"])  # small models write a few words where a long text belongs
def test_a_form_draws_itself_when_there_is_no_spec(spec):
    chart = fill(Design(title="A point", subtitle="", form="pairs", rows=PAIRS, spec=spec), IN_EXAMPLES)
    assert "yOffset" in chart.spec["encoding"]
    assert [r["value"] for r in chart.spec["data"]["values"]] == [84, 70, 53, 40]


def test_pairs_with_one_question_become_bars_named_by_group():
    chart = fill(Design(title="A point", subtitle="", form="pairs", rows=PAIRS[:2], spec=""), IN_EXAMPLES)
    assert "yOffset" not in chart.spec["encoding"]
    assert [r["label"] for r in chart.spec["data"]["values"]] == ["No prenup", "Prenup"]


def test_pairs_without_a_shared_label_become_bars():
    rows = [r.model_copy(update={"label": f"{r.label}, {r.group}"}) for r in PAIRS]
    chart = fill(Design(title="A point", subtitle="", form="pairs", rows=rows, spec=""), IN_EXAMPLES)
    assert "yOffset" not in chart.spec["encoding"] and len(chart.spec["data"]["values"]) == 4


def test_bars_leave_room_for_the_text_at_their_end():
    short, long = (fill(design(form="bars", spec={}, ids=["a"], labels=["All"]), {"a": finding(6.16, unit)}).spec["padding"]["right"]
                   for unit in ("percent", "per 1,000 people"))
    assert 30 < short < long


def test_the_model_is_asked_for_a_few_charts_but_fewer_still_count():
    wanted = at_least(3)
    assert wanted.model_json_schema()["properties"]["charts"]["minItems"] == 3
    assert wanted(points=[], charts=[GOOD]).charts == [GOOD]


@pytest.mark.parametrize("findings, asked_for", [(1, 1), (3, 2), (6, 3), (30, 3)])
def test_more_findings_ask_for_more_charts(monkeypatch, findings, asked_for):
    formats = []

    def fake_reader(prompt, output_format, setting):
        formats.append(output_format.model_json_schema()["properties"]["charts"]["minItems"])
        return Scripted([BAD], [design(title="Fixed")]) if len(formats) == 1 else Scripted([design(title="Fixed")])

    monkeypatch.setattr("relationship_explorer.charts.reader", fake_reader)
    draw("q", {f"r1f{i + 1}": finding(10 + i) for i in range(findings)})
    assert formats == [asked_for, 1]  # the second time, only the failed one


@pytest.mark.parametrize("label, about, fits", [
    ("Men", {"group": "Women", "measure": "Preferred length"}, False), ("Women", {"group": "American men"}, False),
    ("Women's ideal", {"group": "Women"}, True), ("Men", {"group": "UK adults", "measure": "Men who don't mind"}, True),
    ("Average American", {"group": "American men"}, True), ("Males", {"group": "Men"}, True)])
def test_a_label_cant_give_a_number_to_the_other_sex(label, about, fits):
    draw_it = lambda: fill(design(ids=["a"], labels=[label], title="A point"), {"a": finding(72, **about)})
    if fits:
        assert draw_it().findings
    else:
        with pytest.raises(ValueError, match="isn't about"):
            draw_it()


def test_long_names_wrap_onto_two_lines():
    name = "Engaged or married millennials, 2023"
    chart = fill(design(spec={}, ids=["a", "b"], labels=[name, "Everyone"]), {"a": finding(47, year=2023), "b": finding(3)})
    lines = chart.spec["encoding"]["y"]["axis"]["labelExpr"]
    assert '["Engaged or married", "millennials, 2023"]' in lines and "Everyone" in lines
    assert "labelExpr" not in fill(design(spec={}), FOUND).spec["encoding"]["y"]["axis"]


def test_a_crowd_stands_close_together():
    assert fill(design(form="people", spec={}, ids=["a"], labels=["Yes"]), {"a": finding(72)}).spec["width"] == {"step": 30}


def test_a_redone_design_is_found_by_its_title():
    extra = design(title="Something else", ids=["r1f3"], labels=["All"])
    charts, _ = draw("q", FOUND, Scripted([GOOD, BAD], [extra, design(title="Broken", ids=["r1f4"], labels=["All"])]))
    assert [(c.title, c.plain) for c in charts] == [("Men mind less", False), ("Broken", False)]


def test_a_chart_with_nothing_new_is_left_out():
    again = design(title="Again", ids=["r1f2"], labels=["Women"])
    assert [c.title for c in draw("q", FOUND, Scripted([GOOD, again]))[0]] == ["Men mind less"]


@pytest.mark.parametrize("values, labels, mark", [
    ((5.17, 6.3), ("Average man", "Women's pick"), "point"),
    ((6.0, 6.16), ("Average man", "Women's pick"), "bar"),  # zoomed in, a small gap would look big
    ((5.17, 6.3), ("Average American erect length", "Women's ideal erect length"), "bar")])  # names would touch on a phone
def test_dots_only_when_the_gap_is_real_and_the_names_fit(values, labels, mark):
    found = {i: finding(v, "inches", measure="Men and women") for i, v in zip("ab", values)}
    chart = fill(design(form="dots", spec={}, ids=["a", "b"], labels=labels), found)
    assert chart.spec["layer"][0]["mark"]["type"] == mark


def test_a_source_line_drops_the_number_a_conference_gave_the_title():
    assert source_line(finding(72, title="(139) What do people prefer?")).startswith("What do people prefer?")
