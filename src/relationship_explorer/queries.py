"""Read-only questions the page, the agent and the evals ask of the explorer database.

Every function returns a Result: the rows to chart, how many posts or people are behind
them, and where they come from. Preference counts are of posts, never rows, so one long
post can't count twice.
"""

from pathlib import Path

import duckdb
from pydantic import BaseModel, ConfigDict, computed_field

from relationship_explorer.build import DB_PATH
from relationship_explorer.db import CLAIM_KEY_SQL
from relationship_explorer.schema import About, Gender, Platform, Stance, Topic

THIN = 30  # posts or people; below this there's too little to say
MAX_QUOTES = 50

_POSTED = "p.posted_at AT TIME ZONE 'UTC'"
_YEAR = f"year({_POSTED})"
GROUPS = {
    "topic": "f.topic",
    "stance": "f.stance",
    "platform": "p.platform",
    "speaker_gender": "coalesce(f.speaker_gender, 'not stated')",
    "about": "coalesce(a.about, 'not tagged')",  # claims only
    "year": f"CAST({_YEAR} AS VARCHAR)",
}
_SAY_SOURCE = "Preferences and claims extracted from public posts"


class Filters(BaseModel):
    """Which preference rows to look at. Everything left empty matches all."""

    model_config = ConfigDict(extra="forbid")

    topic: Topic | None = None
    stance: Stance | None = None
    about: About | None = None  # who a claim is about; matches claims only
    dealbreaker: bool | None = None
    speaker_gender: Gender | None = None
    platform: Platform | None = None
    year_from: int | None = None
    year_to: int | None = None


class Result(BaseModel):
    name: str
    args: dict
    rows: list[dict]
    n: int  # posts or people behind the rows
    unit: str
    source: str
    note: str = ""

    @computed_field
    @property
    def thin(self) -> bool:
        return self.n < THIN


def open_db(path: Path = DB_PATH) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(path), read_only=True)


def _rows(con: duckdb.DuckDBPyConnection, sql: str, params: list) -> list[dict]:
    cursor = con.execute(sql, params)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _matching(filters: Filters, group_by: str | None = None) -> tuple[str, list, str]:
    """FROM and WHERE for the filters, their values, and the same without the year limits.

    The last one finds the undated posts a year filter or year group leaves out.
    """
    where, params = ["true"], []
    for column in ("topic", "stance", "dealbreaker", "speaker_gender"):
        if (value := getattr(filters, column)) is not None:
            where.append(f"f.{column} = ?")
            params.append(value)
    if filters.about is not None:
        where.append("a.about = ?")
        params.append(filters.about)
    if group_by == "about":
        where.append("f.stance = 'claims'")
    if filters.platform is not None:
        where.append("p.platform = ?")
        params.append(filters.platform)
    base = f"FROM preferences f JOIN posts p USING (post_id) LEFT JOIN claim_about a ON a.claim_key = {CLAIM_KEY_SQL} WHERE "
    undated = base + " AND ".join([*where, "p.posted_at IS NULL"])
    # Years are whole numbers checked by Filters, so they can sit in the SQL and leave params the same for both.
    if filters.year_from is not None:
        where.append(f"{_YEAR} >= {filters.year_from}")
    if filters.year_to is not None:
        where.append(f"{_YEAR} <= {filters.year_to}")
    if group_by == "year":
        where.append("p.posted_at IS NOT NULL")
    return base + " AND ".join(where), params, undated


def _undated_note(con: duckdb.DuckDBPyConnection, filters: Filters, undated: str, params: list, dated: bool) -> str:
    if not dated and filters.year_from is None and filters.year_to is None:
        return ""
    n = con.execute(f"SELECT count(DISTINCT p.post_id) {undated}", params).fetchone()[0]
    return f"{n:,} post{' has' if n == 1 else 's have'} no date and {'is' if n == 1 else 'are'} left out." if n else ""


def _reddit_claims_note(con: duckdb.DuckDBPyConnection, matching: str, params: list) -> str:
    """Reddit claims are often stories, and their about tag gives the one person's gender."""
    n = con.execute(f"SELECT count(DISTINCT p.post_id) {matching} AND p.platform = 'reddit'", params).fetchone()[0]
    return ("Many Reddit claims tell a story about one ex or partner, so they don't all describe women or men in "
            "general.") if n else ""


def _args(filters: Filters, **others) -> dict:
    return filters.model_dump(mode="json", exclude_none=True) | {k: v for k, v in others.items() if v is not None}


def count_preferences(con: duckdb.DuckDBPyConnection, filters: Filters, group_by: str | None = None) -> Result:
    """How many posts state something, and how many of those with their own preference call it a dealbreaker."""
    if group_by is not None and group_by not in GROUPS:
        raise ValueError(f"group_by must be one of {', '.join(GROUPS)}")
    dated = group_by == "year"
    matching, params, undated = _matching(filters, group_by)
    n = con.execute(f"SELECT count(DISTINCT p.post_id) {matching}", params).fetchone()[0]
    rows = _rows(con, f"""
        SELECT {GROUPS[group_by] if group_by else "'all'"} AS label,
               count(DISTINCT p.post_id) AS posts,
               count(DISTINCT p.post_id) FILTER (WHERE f.stance IN ('wants', 'avoids')) AS own,
               count(DISTINCT p.post_id) FILTER (WHERE f.dealbreaker) AS dealbreakers,
               dealbreakers / nullif(own, 0) AS dealbreaker_share
        {matching} GROUP BY label ORDER BY {"label" if dated else "posts DESC, label"}""", params)
    note = _undated_note(con, filters, undated, params, dated)
    if filters.about is not None or group_by == "about":
        note = f"{note} {_reddit_claims_note(con, matching, params)}".strip()
    if dated and con.execute(f"SELECT count(DISTINCT p.platform) {matching}", params).fetchone()[0] > 1:
        note = (f"{note} The mix of platforms changes from year to year, which can look like a trend. "
                "To compare years, filter to one platform.").strip()
    return Result(name="count_preferences", args=_args(filters, group_by=group_by), rows=rows, n=n, unit="posts",
                  source=_SAY_SOURCE, note=note)


def get_quotes(con: duckdb.DuckDBPyConnection, filters: Filters, limit: int = 10) -> Result:
    """Quotes with links. The order is a hash of the post id: the same every time, and no post is favored."""
    if not 1 <= limit <= MAX_QUOTES:
        raise ValueError(f"limit must be 1 to {MAX_QUOTES}")
    matching, params, undated = _matching(filters)
    n = con.execute(f"SELECT count(DISTINCT p.post_id) {matching}", params).fetchone()[0]
    rows = _rows(con, f"""
        SELECT p.post_id, f.quote, list_sort(list(DISTINCT f.topic)) AS topics, f.stance, p.platform, p.channel,
               strftime({_POSTED}, '%Y-%m-%d') AS date, any_value(f.source_url) AS url
        {matching} GROUP BY p.post_id, f.quote, f.stance, p.platform, p.channel, p.posted_at
        ORDER BY hash(p.post_id), f.quote, f.stance LIMIT {limit}""", params)
    return Result(name="get_quotes", args=_args(filters, limit=limit), rows=rows, n=n, unit="posts",
                  source=_SAY_SOURCE, note=_undated_note(con, filters, undated, params, False))


def data_coverage(con: duckdb.DuckDBPyConnection) -> Result:
    """What the data holds: posts collected, and posts a preference or claim was found in, by platform."""
    rows = _rows(con, f"""
        SELECT p.platform, count(*) AS posts_collected,
               count(*) FILTER (WHERE p.post_id IN (SELECT post_id FROM preferences)) AS posts_with_preferences,
               strftime(min({_POSTED}), '%Y-%m-%d') AS first, strftime(max({_POSTED}), '%Y-%m-%d') AS last
        FROM posts p GROUP BY p.platform ORDER BY p.platform""", [])
    return Result(name="data_coverage", args={}, rows=rows, n=sum(r["posts_collected"] for r in rows), unit="posts",
                  source=_SAY_SOURCE, note="A platform with 0 posts_with_preferences can't be counted or quoted.")


_PARTNERED = "Asked of people who had a partner in 2017."
_EVER = "Asked of people who have ever had a partner, about their current or last one."
_DATERS = "Asked only of people who had dated or met someone new in the past year."
# The survey questions people can ask about, and who was asked each. "how_met" covers all the met_* columns.
SURVEY_QUESTIONS = {
    "how_met": f"{_EVER} People could name more than one way, so the shares pass 100%.",
    "met_online": _EVER,
    "met_online_how": _EVER,
    "sex_frequency": _PARTNERED,
    "relationship_quality": _PARTNERED,
    "who_earned_more": f"{_EVER} [Partner Name] stands for the partner.",
    "dated_others_past_year": "Asked of everyone: did they meet anyone new for dating, romance or sex in the past year?",
    "used_app_past_year": f"{_DATERS} Did they use a phone app to do it?",
    "app_most_used": "Asked only of people who had used a dating app in the past year.",
}
_HOW_MET = {
    "met_online": "online", "met_through_friends": "through friends", "met_through_family": "through family",
    "met_through_work": "through work", "met_at_bar_or_restaurant": "at a bar or restaurant",
    "met_in_school": "in school", "met_in_college": "in college", "met_through_church": "through church",
}
_YES_NO = {"met_online", "dated_others_past_year", "used_app_past_year"}
SURVEY_GROUPS = {
    "gender": "gender",
    "age_group": "CASE WHEN age < 30 THEN '18-29' WHEN age < 45 THEN '30-44' WHEN age < 60 THEN '45-59' "
                 "WHEN age >= 60 THEN '60+' END",
    "partnership": "partnership",
    "education": "education",
}
PARTNERSHIPS = ("married", "partnered, not married", "unpartnered, has had past partner", "never had a partner")
_HCMST_SOURCE = "How Couples Meet and Stay Together (Stanford), US adults, 2017"
_SPEED_SOURCE = "Columbia speed dating experiment (Fisman and Iyengar), 2002 to 2004"
_TRAITS = {"attr": "attractive", "sinc": "sincere", "intel": "intelligent", "fun": "fun", "amb": "ambitious",
           "shar": "shared interests"}


def survey_share(con: duckdb.DuckDBPyConnection, question: str, by: str | None = None,
                 partnership: str | None = None) -> Result:
    """Weighted shares of US adults giving each answer. Refusals and people who weren't asked leave the base."""
    if question not in SURVEY_QUESTIONS:
        raise ValueError(f"question must be one of {', '.join(SURVEY_QUESTIONS)}")
    if by is not None and by not in SURVEY_GROUPS:
        raise ValueError(f"by must be one of {', '.join(SURVEY_GROUPS)}")
    if partnership is not None and partnership not in PARTNERSHIPS:
        raise ValueError(f"partnership must be one of {'; '.join(PARTNERSHIPS)}")
    group = SURVEY_GROUPS[by] if by else "'all'"
    people = f"FROM couples WHERE {group} IS NOT NULL" + (" AND partnership = ?" if partnership else "")
    params = [partnership] if partnership else []

    def yes_share(column: str, label: str) -> list[dict]:
        return _rows(con, f"""
            SELECT '{label}' AS label, {group} AS "group", count(*) FILTER (WHERE {column}) AS people,
                   coalesce(sum(weight) FILTER (WHERE {column}), 0) / sum(weight) AS share
            {people} AND {column} IS NOT NULL GROUP BY "group" ORDER BY "group" """, params)

    column = "met_online" if question == "how_met" else question
    answered = f"{people} AND {column} IS NOT NULL" + ("" if column in _YES_NO else f" AND {column} != 'Refused'")
    n = con.execute(f"SELECT count(*) {answered}", params).fetchone()[0]
    if question == "how_met":
        rows = [row for flag, label in _HOW_MET.items() for row in yes_share(flag, label)]
        rows.sort(key=lambda r: (r["group"], -r["share"]))
    elif question in _YES_NO:
        rows = yes_share(question, "yes")
    else:
        rows = _rows(con, f"""
            SELECT {question} AS label, {group} AS "group", count(*) AS people,
                   sum(weight) / sum(sum(weight)) OVER (PARTITION BY {group}) AS share
            {answered} GROUP BY label, "group" ORDER BY "group", share DESC, label""", params)
    if by is None:
        rows = [{k: v for k, v in r.items() if k != "group"} for r in rows]
    args = {k: v for k, v in {"question": question, "by": by, "partnership": partnership}.items() if v}
    return Result(name="survey_share", args=args, rows=rows, n=n, unit="people", source=_HCMST_SOURCE,
                  note=f"{SURVEY_QUESTIONS[question]} Shares are weighted to US adults in 2017.")


def speed_dating_stated_vs_chosen(con: duckdb.DuckDBPyConnection, gender: str | None = None) -> Result:
    """What people said they look for, beside how closely each rating went with saying yes."""
    if gender not in (None, "woman", "man"):
        raise ValueError("gender must be woman or man")
    where = "WHERE gender = ?" if gender else ""
    params = [gender] if gender else []
    # Most waves shared 100 points among the traits; waves 6 to 9 rated each 1 to 10. Scale each person to 100.
    total = " + ".join(f"{t}1_1" for t in _TRAITS)
    stated = {r["gender"]: r for r in _rows(con, f"""
        SELECT gender, count(*) AS n, {', '.join(f'avg(100 * {t}1_1 / total) AS {t}' for t in _TRAITS)}
        FROM (SELECT DISTINCT ON (iid) *, nullif({total}, 0) AS total FROM speed_dates {where} ORDER BY iid)
        WHERE total IS NOT NULL GROUP BY gender""", params)}
    chosen = _rows(con, f"""
        SELECT gender, {', '.join(f'corr({t}, dec::INTEGER) AS {t}' for t in _TRAITS)}
        FROM speed_dates {where} GROUP BY gender ORDER BY gender""", params)
    rows = [{"gender": c["gender"], "trait": name, "stated_points": stated[c["gender"]][t], "link_with_yes": c[t]}
            for c in chosen if c["gender"] in stated for t, name in _TRAITS.items()]
    return Result(name="speed_dating_stated_vs_chosen", args={"gender": gender} if gender else {}, rows=rows,
                  n=sum(r["n"] for r in stated.values()), unit="people", source=_SPEED_SOURCE,
                  note="stated_points: share of 100 points given to each trait before the event. link_with_yes: "
                       "correlation between rating a date high on the trait and saying yes to them. "
                       "Columbia graduate students in New York, not the general public.")
