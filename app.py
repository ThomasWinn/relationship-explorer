"""The Streamlit page: ask a question and get charts, or count and read the posts yourself.

Run it with: uv run streamlit run app.py
"""

import contextlib
import os
import re
from html import escape

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from relationship_explorer import answer, queries
from relationship_explorer.charts import Chart, source_line
from relationship_explorer.queries import THIN, Filters, Result
from relationship_explorer.review import improve
from relationship_explorer.schema import About, Gender, Platform, Stance, Topic

BLUE = "#257de0"
EXAMPLES = ["How important are looks in relationships?", "Are married people happier?", "How do most couples meet now?",
            "Do opposites attract?", "What makes couples break up?", "Can you be happy staying single?"]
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
    """A count of posts: its chart, how many it rests on, and where it comes from."""
    rows = pd.DataFrame(result.rows)
    about = ", ".join(f"{tidy(k)}: {tidy(v)}" for k, v in result.args.items())
    st.markdown(f"**Posts{' · ' if about else ''}{plain(about)}**")
    if rows.empty or not result.n:
        st.info("Nothing matches.")
    elif "group_by" not in result.args:
        row, cells = result.rows[0], st.columns(3)
        cells[0].metric("Posts", f"{row['posts']:,}")
        if row["own"]:
            cells[1].metric("State their own want or avoid", f"{row['own']:,}")
            cells[2].metric("Call it a dealbreaker", f"{row['dealbreakers']:,}")
            if row["own"] < THIN and not result.thin:
                st.warning(f"Too little data to say how often it's a dealbreaker: {row['own']:,} posts.")
    else:
        rows["label"] = rows["label"].map(tidy)
        enough = rows[rows["own"] >= THIN]
        # How many posts each year has depends on what was collected, so a trend needs the share.
        if result.args["group_by"] == "year" and "dealbreaker" not in result.args and len(enough) > 1:
            bars(enough, "dealbreaker_share", "Share of posts with an own want or avoid that call it a dealbreaker", True)
            if len(enough) < len(rows):
                st.caption(f"Years with under {THIN} such posts are only in the table.")
        else:
            bars(rows, "posts", "Posts")
    if result.thin:
        st.warning(f"Too little data to say: {result.n:,} {result.unit}.")
    st.caption(plain(f"{result.n:,} {result.unit}. {result.source}. {result.note}"))
    if not rows.empty:
        with st.expander("Table"):
            st.dataframe(rows, hide_index=True)


def show_chart(chart: Chart) -> None:
    st.markdown(f"#### {plain(chart.title)}")
    if chart.subtitle:
        st.caption(plain(chart.subtitle))
    st.vega_lite_chart(chart.spec, width="stretch")
    # A paper can give several numbers. The one with a sample size says the most about it.
    sources = {chart.url: chart.source} if chart.url else {f.url: source_line(f) for f in sorted(chart.findings, key=lambda f: f.n or 0)}
    links = " · ".join(f"{plain(text)} [Source]({url})" for url, text in sources.items())
    st.caption(f"{plain(chart.note)} {links}".strip())


OPINIONS = """<style>
.say{display:grid;grid-template-columns:minmax(120px,190px) 1fr;gap:4px 20px;padding:14px 0;border-top:1px solid rgba(128,128,128,.25)}
.say b{font-weight:600}.say div{display:flex;flex-wrap:wrap;gap:5px;align-items:center}
.say i{width:13px;height:13px;border-radius:50%;background:#257de0}.say span{font-weight:600;margin-left:6px}
.say p{grid-column:2;margin:4px 0 0;opacity:.85}.say a{color:inherit;opacity:.7;font-size:.85em}
@media(max-width:560px){.say{grid-template-columns:1fr}.say p{grid-column:1}}
</style>"""


def opinions(said: Result) -> str:
    """One dot per post, grouped by the view it gives, with one linked quote under each."""
    parts = []
    for row in said.rows:
        quote = ""
        if row["quotes"]:
            q = row["quotes"][0]
            quote = f'<p>“{escape(q["quote"].strip('"“” '))}” <a href="{escape(q["url"])}" target="_blank">{NAMES[q["platform"]]}</a></p>'
        parts.append(f'<section class="say"><b>{escape(row["view"])}</b><div role="img" aria-label="{row["posts"]} posts">'
                     f'{"<i></i>" * row["posts"]}<span>{row["posts"]}</span></div>{quote}</section>')
    return OPINIONS + "".join(parts)


def show_page(page: answer.Page) -> None:
    st.header(plain(page.headline), anchor=False)
    if page.charts:
        st.subheader("What actually happens", anchor=False)
        if not page.direct:
            st.info("Nothing we found measures this directly. These are the closest charts.")
        for chart in page.charts:
            show_chart(chart)
    elif page.said:
        st.caption("No study or dataset we found has a number for this.")
    if page.takeaway:
        st.subheader("What people say online", anchor=False)
        st.markdown(plain(page.takeaway))
    if page.said:
        st.html(opinions(page.said))
        st.caption(f"One dot is one post. {page.said.n} posts answer this. This is what people post, not a survey.")
    if page.gap:
        st.subheader("The gap", anchor=False)
        st.markdown(plain(page.gap))
    with st.expander("How this was made"):
        st.caption(plain(f"Made {page.made_on} in {page.seconds:.0f} seconds, for ${page.cost:.2f}."))
        if page.left_out:
            st.caption(plain(f"Found but left out: {'; '.join(page.left_out)}."))
        for note in [*page.notes, *page.problems, *page.failed]:
            st.caption(plain(note))


def find(question: str, fresh: bool) -> answer.Page:
    if not fresh and (kept := answer.saved(question)):
        return kept
    client = tracing()
    with (client.start_as_current_observation(name="answer") if client else contextlib.nullcontext()) as seen, st.status(
            "Looking for data. A new question takes a few minutes.", expanded=True) as status:
        page = answer.answer(question, tell=status.write, review=improve)
        if seen:
            seen.update(output={"charts": len(page.charts), "posts": page.said.n if page.said else 0, "failed": len(page.failed),
                                "cost": round(page.cost, 6)})
        status.update(label="Done", state="complete", expanded=False)
    answer.save(page)
    return page


def ask(question: str, fresh: bool = False) -> None:
    st.session_state.question = question
    st.session_state.asked = (question, fresh)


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
st.markdown("**Relationship explorer**")
st.caption("Ask anything about dating, relationships, marriage or sex. Get charts.")
ask_tab, query_tab, sources_tab = st.tabs(["Ask", "Query", "Sources"])

with queries.open_db() as con:  # opened for each run, so a rebuild isn't locked out
    with ask_tab:
        with st.form("ask", border=False):
            typed = st.text_input("Your question", key="question", placeholder=EXAMPLES[0], max_chars=300)
            if st.form_submit_button("Ask", type="primary") and typed.strip():
                st.session_state.asked = (typed, False)
        with st.container(horizontal=True):
            for example in EXAMPLES:
                st.button(example, on_click=ask, args=(example,), type="tertiary")
        if past := answer.recent():
            with st.expander("Past questions"):
                for question in past:
                    st.button(question, key=f"past {question}", on_click=ask, args=(question,), type="tertiary")
        if asked := st.session_state.pop("asked", None):
            st.session_state.page = find(*asked)
        if "page" in st.session_state:
            show_page(st.session_state.page)
            st.button("Search again from scratch", on_click=ask, args=(st.session_state.page.question, True))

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
