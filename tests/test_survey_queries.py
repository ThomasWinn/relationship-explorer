"""Survey functions, on a few made-up people."""

import duckdb
import pytest

from relationship_explorer.db import create_tables
from relationship_explorer.queries import speed_dating_stated_vs_chosen, survey_share

PEOPLE = [  # caseid, weight, partnership, gender, age, sex_frequency, met_online, met_through_friends, used_app
    (1, 3.0, "married", "woman", 25, "Once a month or less", True, True, None),
    (2, 1.0, "married", "man", 40, "Once or twice a week", False, True, None),
    (3, 5.0, "married", "man", 70, "Refused", False, False, None),
    (4, 1.0, "partnered, not married", "woman", 30, "Once or twice a week", None, None, True),
    (5, 1.0, "unpartnered, has had past partner", "man", 30, None, None, None, False),
]
TRAITS = ("attr", "sinc", "intel", "fun", "amb", "shar")


@pytest.fixture
def con():
    con = duckdb.connect(":memory:")
    create_tables(con)
    for row in PEOPLE:
        con.execute("INSERT INTO couples (caseid, weight, partnership, gender, age, sex_frequency, met_online, "
                    "met_through_friends, used_app_past_year, surveyed_2020, surveyed_2022) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, false, false)", list(row))
    yield con
    con.close()


def date(con, iid, gender, dec, attr, stated):
    con.execute(f"INSERT INTO speed_dates (iid, wave, gender, round, dec, dec_o, match, attr, "
                f"{', '.join(t + '1_1' for t in TRAITS)}) VALUES (?, 1, ?, 10, ?, false, false, ?, ?, ?, ?, ?, ?, ?)",
                [iid, gender, dec, attr, *stated])


def test_shares_are_weighted_and_refusals_leave_the_base(con):
    result = survey_share(con, "sex_frequency", partnership="married")
    assert [(r["label"], r["people"], r["share"]) for r in result.rows] == [
        ("Once a month or less", 1, 0.75), ("Once or twice a week", 1, 0.25)]
    assert result.n == 2 and result.unit == "people"


def test_shares_add_up_within_each_group(con):
    rows = survey_share(con, "sex_frequency", by="gender").rows
    totals = {}
    for r in rows:
        totals[r["group"]] = totals.get(r["group"], 0) + r["share"]
    assert totals == pytest.approx({"woman": 1, "man": 1})


def test_age_groups(con):
    assert {r["group"] for r in survey_share(con, "sex_frequency", by="age_group").rows} == {"18-29", "30-44"}


def test_yes_no_question_gives_the_yes_share_and_says_who_was_asked(con):
    result = survey_share(con, "used_app_past_year")
    assert [(r["label"], r["people"], r["share"]) for r in result.rows] == [("yes", 1, 0.5)]
    assert result.n == 2 and "dated or met someone new" in result.note and "2017" in result.note


def test_a_yes_share_of_zero_is_still_a_row(con):
    assert survey_share(con, "used_app_past_year", partnership="unpartnered, has had past partner").rows == [
        {"label": "yes", "people": 0, "share": 0.0}]


def test_how_met_lists_each_way(con):
    result = survey_share(con, "how_met")
    rows = {r["label"]: r for r in result.rows}
    assert rows["online"]["share"] == pytest.approx(3 / 9) and rows["through friends"]["share"] == pytest.approx(4 / 9)
    assert result.n == 3 and "more than one" in result.note


def test_nobody_left_is_an_empty_result(con):
    result = survey_share(con, "relationship_quality")
    assert result.n == 0 and result.rows == [] and result.thin


def test_unknown_names_are_refused(con):
    with pytest.raises(ValueError, match="question"):
        survey_share(con, "caseid")
    with pytest.raises(ValueError, match="by"):
        survey_share(con, "sex_frequency", by="caseid")
    with pytest.raises(ValueError, match="partnership"):
        survey_share(con, "sex_frequency", partnership="divorced")
    with pytest.raises(ValueError, match="gender"):
        speed_dating_stated_vs_chosen(con, gender="nonbinary")


def test_stated_points_count_each_person_once_and_scale_to_100(con):
    # Person 1 had three dates and gives looks 40 of 100; person 2 rated all six 5 of 10, so looks gets a sixth.
    for dec, attr in ((True, 9), (True, 8), (False, 3)):
        date(con, 1, "man", dec, attr, (40, 20, 20, 20, 0, 0))
    date(con, 2, "man", False, 2, (5, 5, 5, 5, 5, 5))
    result = speed_dating_stated_vs_chosen(con, gender="man")
    looks = next(r for r in result.rows if r["trait"] == "attractive")
    assert looks["stated_points"] == pytest.approx((40 + 100 / 6) / 2)
    assert looks["link_with_yes"] > 0.9
    assert result.n == 2 and result.unit == "people" and len(result.rows) == 6
    assert "Columbia" in result.note
