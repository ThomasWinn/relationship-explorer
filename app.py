"""The Streamlit page: ask the agent a question, or count and read the posts yourself.

Run it with: uv run streamlit run app.py
"""

import os
import re

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from relationship_explorer import agent, queries
from relationship_explorer.queries import THIN, Filters, Result
from relationship_explorer.schema import About, Gender, Platform, Stance, Topic

BLUE = "#257de0"
EXAMPLES = ["How often do people call height a dealbreaker?", "What share of married people have sex once a month or less?",
            "Do people choose looks more than they say they do?"]
NAMES = {"youtube": "YouTube", "bluesky": "Bluesky", "reddit": "Reddit"}


def plain(text: str) -> str:
    """Model-written text with Markdown switched off, so it can't add links, images or math."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!$|<>~:&])", r"\\\1", text)


def tidy(value) -> str:
    return str(value).replace("_", " ")


def bars(rows: pd.DataFrame, measure: str, title: str, percent: bool = False) -> None:
    """Horizontal bars in the order given, with the value at each tip."""
    shape = ".0%" if percent else (",.0f" if rows[measure].abs().max() >= 1 else ".2f")
    base = alt.Chart(rows).encode(
        y=alt.Y("label:N", sort=None, title=None, axis=alt.Axis(labelLimit=260, ticks=False, domain=False)),
        x=alt.X(f"{measure}:Q", title=title, axis=alt.Axis(format=shape, tickCount=4)),
        tooltip=[alt.Tooltip("label:N", title=" "), alt.Tooltip(f"{measure}:Q", title=title, format=shape)])
    chart = (base.mark_bar(color=BLUE, height=16, cornerRadiusEnd=4)
             + base.mark_text(align="left", dx=5).encode(text=alt.Text(f"{measure}:Q", format=shape)))
    st.altair_chart(chart.properties(height=alt.Step(26)), width="stretch")


def quotes(rows: list[dict]) -> None:
    for r in rows:
        st.text(f"“{r['quote']}”")  # st.text shows a stranger's words exactly as written
        when = f", {r['date']}" if r["date"] else ""
        st.caption(f"[{NAMES[r['platform']]}{when}]({r['url']}) · {', '.join(map(tidy, r['topics']))} · {r['stance']}")


def show(result: Result) -> None:
    """One result: its chart, how many it rests on, and where it comes from."""
    if result.name == "get_quotes":
        return
    rows = pd.DataFrame(result.rows)
    about = ", ".join(f"{tidy(k)}: {tidy(v)}" for k, v in result.args.items())
    title = {"count_preferences": "Posts", "survey_share": "Survey", "data_coverage": "Posts collected",
             "speed_dating_stated_vs_chosen": "Speed dating"}[result.name]
    st.markdown(f"**{title}{' · ' if about else ''}{plain(about)}**")
    if rows.empty or not result.n:
        st.info("Nothing matches.")
    elif result.name == "count_preferences" and "group_by" not in result.args:
        row, cells = result.rows[0], st.columns(3)
        cells[0].metric("Posts", f"{row['posts']:,}")
        if row["own"]:
            cells[1].metric("State their own want or avoid", f"{row['own']:,}")
            cells[2].metric("Call it a dealbreaker", f"{row['dealbreakers']:,}")
            if row["own"] < THIN and not result.thin:
                st.warning(f"Too little data to say how often it's a dealbreaker: {row['own']:,} posts.")
    elif result.name == "count_preferences":
        rows["label"] = rows["label"].map(tidy)
        enough = rows[rows["own"] >= THIN]
        # How many posts each year has depends on what was collected, so a trend needs the share.
        if result.args["group_by"] == "year" and "dealbreaker" not in result.args and len(enough) > 1:
            bars(enough, "dealbreaker_share", "Share of posts with an own want or avoid that call it a dealbreaker", True)
            if len(enough) < len(rows):
                st.caption(f"Years with under {THIN} such posts are only in the table.")
        else:
            bars(rows, "posts", "Posts")
    elif result.name == "survey_share":
        for group, part in rows.groupby("group", sort=False) if "group" in rows else [(None, rows)]:
            if group:
                st.caption(plain(str(group)))
            bars(part, "share", "Share of US adults asked", True)
    elif result.name == "speed_dating_stated_vs_chosen":
        for gender, part in rows.rename(columns={"trait": "label"}).groupby("gender"):
            st.caption({"woman": "Women", "man": "Men"}[gender])
            said, did = st.columns(2)
            with said:
                bars(part, "stated_points", "Said: points out of 100")
            with did:
                bars(part, "link_with_yes", "Did: link between the rating and a yes")
    if result.thin:
        st.warning(f"Too little data to say: {result.n:,} {result.unit}.")
    st.caption(plain(f"{result.n:,} {result.unit}. {result.source}. {result.note}"))
    if not rows.empty:
        with st.expander("Table"):
            st.dataframe(rows, hide_index=True)


def show_reply(reply: agent.Reply) -> None:
    for problem in reply.problems:
        st.error(plain(problem))
    if reply.answer is None:
        return
    st.subheader(plain(reply.answer.headline), anchor=False)
    shown = [reply.results[i] for i in dict.fromkeys(reply.answer.result_ids) if i in reply.results]
    cited = [row for q in dict.fromkeys(reply.answer.quote_ids) if (row := agent.quote(reply.results, q))]
    say, do = [r for r in shown if r.name not in agent.DO], [r for r in shown if r.name in agent.DO]
    if cited or any(r.name != "get_quotes" for r in say):
        st.header("What people say", anchor=False)
        for result in say:
            show(result)
        quotes(cited)
    if do:
        st.header("What people do", anchor=False)
        for result in do:
            show(result)
    st.markdown(f"**Caveat:** {plain(reply.answer.caveat)}")


@st.cache_resource
def tracing():
    if not os.environ.get("LANGFUSE_PUBLIC_KEY"):
        return None
    from langfuse import get_client

    return get_client()  # counts and timings only: no question, post or answer text


def pick(label: str, options, key: str):
    return st.selectbox(label, [None, *(str(o) for o in options)], key=key,
                        format_func=lambda o: "Any" if o is None else NAMES.get(o, tidy(o)))


load_dotenv()
st.set_page_config(page_title="Relationship explorer")
st.title("Relationship explorer", anchor=False)
st.caption("What people say about dating, next to what studies show they do.")
ask_tab, query_tab, sources_tab = st.tabs(["Ask", "Query", "Sources"])

with queries.open_db() as con:  # opened for each run, so a rebuild isn't locked out
    with ask_tab:
        with st.form("ask", border=False):
            question = st.text_input("Your question", placeholder=EXAMPLES[0], max_chars=300)
            asked = st.form_submit_button("Ask", type="primary")
        st.caption("Try: " + " · ".join(EXAMPLES))
        if asked and question.strip():
            with st.spinner("Looking through the data…"):
                st.session_state.reply = agent.ask(question, agent.ChatModel(), con, tracing())
        if "reply" in st.session_state:
            show_reply(st.session_state.reply)

    with query_tab:
        left, middle, right = st.columns(3)
        with left:
            topic = pick("Topic", Topic, "topic")
            platform = pick("Platform", Platform, "platform")
        with middle:
            stance = pick("Stance", Stance, "stance")
            gender = pick("Writer's gender", Gender, "gender")
        with right:
            about = pick("Who a claim is about", About, "about")
            group = pick("Group by", queries.GROUPS, "group")
        only = st.checkbox("Dealbreakers only", key="only")
        filters = Filters(topic=topic, stance=stance, about=about, platform=platform, speaker_gender=gender,
                          dealbreaker=True if only else None)
        show(queries.count_preferences(con, filters, group))

    with sources_tab:
        found = queries.get_quotes(con, filters, queries.MAX_QUOTES)
        st.markdown(f"**The posts behind the Query tab.** {len(found.rows)} quotes, from {found.n:,} matching posts.")
        quotes(found.rows)
        st.header("What the data holds", anchor=False)
        st.dataframe(pd.DataFrame(queries.data_coverage(con).rows), hide_index=True)
        st.markdown(f"What people do comes from two studies: {queries._HCMST_SOURCE}, and the {queries._SPEED_SOURCE}.")
