# Relationship explorer: build plan

Updated Dec 25, 2026. What gets built each week and how it's measured. Choices already made, with their numbers, are in
[DESIGN.md](../DESIGN.md).

## Goal

By March 2027, have a public **relationship explorer** built on multi-agent design with measured tradeoffs, a research agent that finds published studies and checks how they're cited, LLM tracing, and design decisions written down in public. Its question: what do people say about dating, marriage and relationships, and what do they actually do, according to real data from papers and surveys?

What it does: on a simple Streamlit page, you ask a relationship question in plain English ("How often do people say height is a deal-breaker?" or "What share of married couples rarely have sex?"). It answers with a simple chart, counts, real quotes with links, the studies behind the facts, and a plain note when the data is too thin to say.

It keeps two kinds of evidence apart:

- **What people say:** preferences and claims pulled out of YouTube comments on street-interview, dating and relationship videos, plus Bluesky posts and Reddit posts from 2017 to 2026 (Arctic Shift archive). Older Reddit posts from the Webis TL;DR dataset (2006 to 2016, CC BY 4.0) are stored too, but have no dates. This and the two choice datasets below are the data you collect and store up front.
- **What people do:** real choices from the Columbia speed dating experiment (who said yes to whom) and HCMST (how couples met and whether they stayed together), which you query directly, plus papers and sources that the research agent finds for each question, such as published studies, the General Social Survey or Pew reports. Each comes with its journal or publisher, year, sample size, DOI and the sentence that supports the claim. At lower trust, it also reads the dating apps' own data blogs and news coverage, labeled as such.

## Design

A Streamlit page is the way in, from week 4: you type a question and see the answer, chart and sources, and the README links a live copy. The pipeline and the evals run as plain Python scripts, so they test the agents' functions and never depend on the page. Once the repo is public in week 5, a small MCP server offers the same functions as read-only tools, so people can ask from Claude or another MCP client. The project's own agents call the functions directly, which keeps their traces, cost and latency measurable.

- **Interface:** a Streamlit page with three views: query (counts and a chart over the table), sources (the posts behind a number) and ask (the agents answer a whole question). In week 6 the research agent adds a fourth, studies (published studies on a question, each with the sentence that supports a claim). Each view calls plain Python functions, which the evals test directly. Output: tables and charts show on the page, and ask can also save the whole answer as a Markdown file for the README.
- **Agent workflow:** It is a multi-agent workflow with fixed handoffs, not agents choosing who goes next. The planner splits the question; the researcher and the analyst work side by side; the checker reviews both before anything is answered. Fixed handoffs are easier to trace, eval and explain, and DESIGN.md says so.
- **Research agent:** searches OpenAlex and Semantic Scholar for studies on the question. For each paper it records title, authors, year, venue, DOI and sample size, and quotes the one sentence that supports the claim, from the abstract or an open-access copy. It never cites a paper it couldn't open.
- **Web source:** after the paper indexes, the researcher runs a web search (Brave Search API) and fetches the pages it picks. It searches a short list of sites first: the apps' own data blogs (OkCupid, Hinge, Tinder, Bumble) and major news outlets. A news story that reports a study is traced back to the study, and the study is cited instead. Search stays a separate, traced tool rather than a model's built-in search, so its results can be tested and replayed.
- **Trust tiers:** every source gets one. 1: peer-reviewed paper. 2: preprint, or a large survey report such as Pew. 3: an app's own data blog, which uses real app data but shares little method and is written partly to market the app. 4: news, opinion or a personal blog.
- **Checker on citations:** compares each claim with the paper's own numbers and with the explorer's own data, and flags claims that are stretched or relabeled. One popular dating-statistics video shows the kinds to catch: a 2015 Medium blog post called a "Tinder study", survey respondents "not looking" turned into "given up", a 2026 paper called 2025, and percentile bins mislabeled. For a web source it also checks that the quoted sentence is on the page, that the trust tier is right, and that a tier 3 or 4 source is never presented as a study.
- **Answer format:** modeled on that video. A claim as the title, a source card (authors, journal, date, DOI, sample size), one highlighted sentence from the paper, then a chart from the explorer's own data. Each part is labeled as what people say or what people do, and the source card shows the source type and trust tier. The answer opens with a straight answer to the question asked and doesn't soften it. A blunt question gets a blunt answer in measured terms, and a popular claim the data doesn't back is called unsupported. What people do comes in when a study speaks to the question, by backing up or contradicting what people say; when none does, the answer says so rather than forcing one in. When only tier 3 or 4 sources back a claim, the title says who claims it ("Hinge says …"), and the card notes that no study confirms it.
- **Query, retrieval or both:** extracted preferences go in a table, and each row keeps the id of its source post, so counts and comparisons come from a query and every quote cites its post. Every post is also stored with an embedding, so open-ended questions the table has no column for, such as "what do people say about trans people in dating?", go to hybrid search (keywords plus embeddings) with reranking, and the answer gives themes with quotes. The planner routes each question: a query for counts, retrieval for open-ended questions, and both when an open-ended topic needs a share, where it retrieves the posts, tags each one's stance and counts them. Write the routing choice up in DESIGN.md as a tradeoff.
- **Model routing:** a cheap model for extraction and a strong model for answers. The evals compare cost per answer and p95 latency against the strong model everywhere.
- **Models and where it runs:** while building, the Streamlit page runs on localhost and the agents call Qwen4-35B-A3B (`qwen/qwen4-35b-a3b`) in LM Studio, through its local OpenAI-compatible server, on your M4 Max MacBook Pro (64 GB). Once the app is deployed, it uses Claude Opus 5.5 (`claude-opus-5-5`). Keep the model behind one config setting, so the same code and evals run against either.
- **Watching videos:** Gemini (`gemini-3.5-flash`, free tier) reads a public YouTube video from its link, the picture once a second plus the sound, and returns a timestamped transcript with each part marked by who's speaking. It's Google's own route, so it stays within YouTube's rules. Gemini only does this one step; Qwen and Opus do everything after it.
- **Speaker roles:** every row says who is speaking: clip (the person in a TikTok or Instagram clip), creator (the YouTuber) or commenter. A creator's takes count as one person's opinion, at trust tier 4, however many he gives. The explorer tests each of his generalizations in three places: his own comments, the wider Bluesky, X and Reddit posts, and the speed dating and HCMST data. If only his comments agree, he's describing his audience.
- **Tracing:** the code sends Langfuse traces for every step of an answer: each agent, each model call and the routing choice. Each failing eval case links to its trace.
- **Light guardrails:** treat post text as untrusted. Keep it inside clear delimiters, never follow instructions found in it, check every extraction against the schema, and put a few posts with planted instructions in the test set. Paper and web page text the research agent fetches gets the same treatment.
- **Charts:** the Streamlit page draws each one live with the answer. The same chart can also be saved as an image, but only for the README, since GitHub can't run the page.
- **Out of scope:** a deployed FastAPI endpoint, and rebuilding charts others cite, such as lifetime partner counts, from the public General Social Survey files.

**Database tables:** one DuckDB file, which runs locally and is fast at counts. It holds what people say and the sources the researcher cites, plus two choice datasets you download yourself: speed dating and HCMST. Every answer can point back to a row: a preference points to its post, and a cited claim points to its source.

| Table | One row is | Main columns | Filled from |
| --- | --- | --- | --- |
| posts | a YouTube comment or Reddit post | post_id, platform, thread_id, url, text, posted_at, fetched_at | YouTube pull and Webis Reddit filter (week 2) |
| preferences | one preference stated in a post | pref_id, post_id, speaker_gender, about_gender, topic (looks, height, income, age, sex, money, chores, cheating and so on), stance (wants, deal-breaker, doesn't care, claims), value, model | the cheap model's extraction, checked against the schema |
| sources | one study or web page the researcher cites | source_id, type, trust tier, title, authors, year, venue, DOI, sample size, url, quoted sentence, fetched_at, archive_url | research agent (week 6) |
| speed_dates | one person's rating of one date | date_id, person_id, partner_id, gender, attractiveness, sincerity, intelligence, fun, ambition, shared interests, said yes, match, stated priorities | Columbia speed dating CSV (week 2) |
| couples | one HCMST respondent and their partner | couple_id, how they met, year met, both partners' education, race and religion, household income band, still together, survey weight | HCMST download (week 2) |

## Week by week

Each week has one milestone and a "done" test you can check in five minutes. Weeks start on Monday.

### Week 1, Dec 14 to 20: access, plumbing and design doc v0

- Download the Webis TL;DR file from Zenodo (3.1 GB) and filter it to dating and relationship subreddits.
- Make a free OpenAlex account for its API key, request a Semantic Scholar API key, which arrives by email, and make a Brave Search API key.
- Make a Google Cloud project and a YouTube Data API key.
- Make a free Bluesky account and an app password for its API. Make an X developer account, buy the smallest credit pack, and set a spending cap of about $30.
- Set up the repo (Python, DuckDB), a Langfuse account, and one traced LLM call.
- Write preference schema v0: topic (height, age, income or job, fitness, education, religion, politics, kids, location, personality, sex, money, chores, cheating, other), wants or avoids or claims, must-have or nice-to-have, speaker gender and age if stated, exact quote, source link.
- Start DESIGN.md: who it's for, what it must never do, and two budgets: target cost per answer and p95 latency.

**Done when:** the Webis dating subset is saved, one call shows up in Langfuse, and DESIGN.md has its budgets.

### Week 2, Dec 21 to 27: collect the YouTube, Bluesky and X batches (light week, Christmas)

- Pick 30 to 50 street-interview, dating and relationship videos.
- Pull titles, descriptions and top-level comments into one raw table with video id and comment id.
- Add three reaction channels, Alexander Grace, Darius M and Hec Speaks: pull their videos and comments the same way, and save the channel name on every row.
- Send all 30 to 50 videos to Gemini for timestamped transcripts, each part marked by who's speaking. That's about 12 hours of video, so spread it over two days to stay on the free tier. Keep transcripts in a private table, out of the public repo.
- Hand-label clip vs creator on 10 of those videos as a frozen test set.
- Search Bluesky and X with the same dating and relationship keywords: a few thousand Bluesky posts, and at most 5,000 X posts (about $25). Add them to the same raw table, with platform, post id and link.
- **Speed dating and HCMST:** download the Columbia speed dating CSV and the HCMST files from Stanford, and load them into the speed_dates and couples tables. Check both datasets' terms before any raw file goes in the public repo. About an hour.

**Done when:** you have a raw table of a few thousand comments.

### Week 3, Dec 28 to Jan 3: extraction and a small test set (light week, New Year)

- Run structured-output extraction over the whole batch (YouTube, Bluesky and X) with a cheap model, traced. Treat comment text as untrusted: keep it inside delimiters, ignore instructions in it, and check every output against the schema. Also store an embedding of every post in DuckDB. Week 8's open-ended search uses these, so the posts never need a second pass.
- Hand-label 150 items: 50 to tune prompts, 100 frozen as the test set. This is smaller than before.

**Done when:** the README shows an extraction score.

### Week 4, Jan 4 to 10: Reddit extraction and one agent behind a Streamlit page

- Reddit batch: about 7,500 posts from 2017 to 2026 (Arctic Shift), spread evenly by year, leaving out r/Tinder and r/hingeapp. It runs on Sonnet 5.6 and costs about $20 to $25; 50 hand-labeled Reddit posts first show how accurate it is there. The page works without it.
- Tag each claim with who it's about (women, men or unclear) in a separate step after extraction, so the extraction scores stay valid. One agent picks from a few fixed query functions and returns a chart, counts and linked quotes. Code draws every number from the results. Put it behind a Streamlit page with three views (query, sources, ask), run on your laptop. The pipeline and evals run as plain Python scripts.

**Done when:** 10 sample questions asked on the page each come back with a chart and sources.

### Week 5, Jan 11 to 17: three agents, measured, and a public repo

**Changed Dec 26, 2026:** the comparison is off for now, and the launch waits for week 6's research agent. See [the handoff](handoff-week-6.md).

- Split into planner (picks the evidence that best answers the question, one kind or several, and breaks the question down), analyst (picks and runs the query functions) and checker (re-runs every number and confirms every quote exists in its source row). The code sends each agent and model call to Langfuse as its own span.
- Run the same questions through one agent and through three. Record faithfulness, cost per answer and p95 latency, keep the design that wins, and write the decision record either way. Do the same for routing: cheap model for extraction and strong model for answers, against the strong model everywhere.
- Build a small database for the live page: the same tables without post text, 35 MB against 2.8 GB, kept in a private repo. Anyone can ask, up to a monthly spend limit set in the Claude Console before the page goes live.
- Make the repo public with a README (charts as images), the Streamlit page live on Streamlit Community Cloud (free), and DESIGN.md.
- Last, if there's time: an MCP server that offers the page's query and sources functions as read-only tools, with no raw SQL. Test it from Claude Code, add setup steps to the README, and record in DESIGN.md why the project's own agents don't go through it.

**Done when:** the repo is public, with the one-vs-three comparison in DESIGN.md.

### Week 6, Jan 18 to 24: research agent and citation eval

- Build the research agent: it searches OpenAlex and Semantic Scholar, stores each paper's title, authors, year, venue, DOI and sample size, and quotes the supporting sentence. Add a studies view to the page, with Langfuse spans like the other agents.
- Add the web source: Brave Search and a page fetcher, searching the app data blogs and major news sites first, with a trust tier on every result.
- Extend the checker to citations and build the citation-accuracy set: 40 claims with known sources, 30 from papers and 10 from app blogs or news, with 10 stretched or relabeled, several taken from the video.

**Done when:** the studies view returns a source card for 5 sample claims, one of them backed by an app's data blog, and the checker flags the stretched claims in the citation set.

### Week 7, Jan 25 to 31: answer evals and an eval gate

- Build the faithfulness check and the 80-question limits set. Each failing case links to its Langfuse trace, and the test set includes a few posts and paper abstracts with planted instructions.
- CI runs the evals on every change and fails if faithfulness, the limits score or citation accuracy drops. Week 8 adds routing accuracy and retrieval recall to the gate.
- Run the one-vs-three comparison again with the researcher in the flow, and write down whether the fourth agent earned its cost.

**Done when:** a change that breaks an answer or a citation fails CI, and the four-agent verdict is in DESIGN.md.

### Week 8, Feb 1 to 7: retrieval, routing and findings

- Add hybrid search over the stored posts (DuckDB full-text search plus the week 3 embeddings) with a reranker, and teach the planner to route each question to a query, to retrieval or to both. Build the routing set (40 questions labeled query, retrieval or both) and the retrieval set (20 open-ended questions with the posts that should come back), and add both to CI.
- Two findings in the answer format, one of them from an open-ended question: a claim, a paper's source card and highlighted sentence, and a chart from your own data that backs the claim up or shows where it breaks down.
- Add a production section to DESIGN.md: failure modes, guardrails, caching, handling of deleted posts and personal data, what you'd change at 1,000 times the traffic, and where LangGraph would fit if the agent flow grew.

**Done when:** routing and retrieval pass their evals in CI, and two findings and the production section exist.

### Week 9, Feb 8 to 11: freeze

- Update the README with all eval, cost and latency results, and draft the public write-up.

**Done when:** the repo runs from a clean clone, and results are current.

## Eval plan

Ten evals, all run by one command and in CI, all logged to Langfuse as scores beside their traces. Extraction stays small; the weight goes to agent-level, cost and latency evals.

| Eval | What it checks | Test set | Score |
| --- | --- | --- | --- |
| Extraction accuracy | Did it pull the right attribute, direction (wants or avoids) and strength? | 100 real items you hand-label, frozen; 50 more for tuning prompts | Precision and recall per attribute |
| Answer faithfulness | Does every number recompute from its query, and does every quote appear word for word in a source row? | 40 questions | Share of answers fully grounded; bad numbers or quotes the checker catches |
| Knowing its limits | Does it say so when the data can't answer? | 40 unanswerable questions mixed with 40 answerable ones | Correct and false "can't tell" rates, reported together |
| One agent vs three | Does the extra structure pay for itself? | The same 40 questions | Faithfulness, cost per answer, p95 latency |
| Citation accuracy | Does each cited paper exist and say what the answer claims, with the right year and sample size? Are stretched or relabeled claims flagged? For a web source: is the quote on the page, is the trust tier right, and is a news story traced back to its study? | 40 claims with known sources: 30 from papers, 10 from app blogs or news; 10 stretched or relabeled | Share of citations fully correct; share of stretched claims flagged; share of trust tiers labeled right |
| Model routing | Does a cheap model for extraction and a strong one for answers keep quality while costing less? | The same 40 questions, against the strong model everywhere | Faithfulness, cost per answer, p95 latency |
| Routing | Does the planner send each question to a query, to retrieval or to both? | 40 questions labeled query, retrieval or both | Share routed right, and which mistakes it makes |
| Retrieval | For an open-ended question, does hybrid search with reranking find the posts that answer it? | 20 open-ended questions, each with the posts that should come back | Recall at 10, and how much reranking adds |
| Clip vs creator | Does Gemini mark each part of a reaction video's transcript with the right speaker? | 10 reaction videos you hand-label, frozen | Share of transcript time given the right speaker, and where the splits land |

One rule keeps the numbers trustworthy:

- CI blocks a change that lowers faithfulness, the limits score or citation accuracy. Keep the score history in the README too, since Langfuse's free tier keeps only 30 days.

## Data sources and tools

Two limits shaped the sources: Reddit's API is closed to independent developers, so Reddit posts come from two archives instead, Arctic Shift (2017 to 2026) and the Webis TL;DR dataset (2006 to 2016), and YouTube's official API won't hand out transcripts of other people's videos. The plan works around both.

| Source or tool | What you get | Cost and limits | Catch |
| --- | --- | --- | --- |
| [Webis TL;DR (Reddit)](https://zenodo.org/records/1043504) | 3.8M Reddit posts from 2006 to 2016, each tagged with its subreddit; filter to dating and relationship subreddits | Free download, one 3.1 GB file; no API or approval needed | CC BY 4.0: public use and model training are allowed with credit to the authors. Posts end in 2016, before Hinge and Bumble were big, so the README names the gap. |
| [YouTube Data API](https://developers.google.com/youtube/v3/determine_quota_cost) | Video titles, descriptions and comments | Free: 10,000 units a day; 100 searches a day; a comments page costs 1 unit | [Caption downloads](https://developers.google.com/youtube/v3/docs/captions/download) need edit rights on the video, so no official transcripts of street interviews. Unofficial transcript tools exist but go against YouTube's terms, so the plan uses Gemini instead (next row). |
| [Gemini API (video)](https://ai.google.dev/gemini-api/docs/generate-content/video-understanding) | Reads a public YouTube video from its link, picture and sound, and returns a timestamped transcript | Free tier: 8 hours of video a day while YouTube links are in preview; about 100 tokens per second of video. Paid 2.5 Flash-Lite is $0.10 per 1M tokens, so 50 videos cost about $0.45 ([pricing](https://ai.google.dev/gemini-api/docs/pricing)) | Public videos only. On the free tier, Google can use what you send to improve its products. Key in .env as GEMINI_API_KEY, made in Google AI Studio. |
| Bluesky API (AT Protocol) | A Twitter-like social network, open to anyone since 2024. Public posts and replies, searchable by keyword, date and language | Free; sign in with an app password, no approval | Much less dating talk than Reddit, and the users skew toward a few groups. The posts collected run from July 2023. Drop deleted posts from your copy. |
| X API | Posts and replies, through keyword search | Pay per use: $0.005 per post read, from prepaid credits, with a cap you set. 5,000 posts cost about $25. | Costs money for every post, so collect once and store. Search results lean on recent posts. Follow X's developer terms, which include removing deleted posts. |
| OpenAlex | Search and metadata for scholarly papers: title, authors, year, venue, DOI, abstract, open-access links | Free account with an API key and $1 of usage a day ([pricing](https://help.openalex.org/access/pricing/)) | No full text of paywalled papers, so quote abstracts or open-access copies only. |
| Semantic Scholar API | A second paper index: search, abstracts and citations | Free; works without a key on a pool shared by everyone, and a requested key starts at 1 request a second ([API page](https://semanticscholar.org/product/api)) | The shared pool is throttled at busy times, so request a key in week 1. |
| Brave Search API | Web search results for the researcher's web source | $5 per 1,000 searches, with $5 of free credit a month ([pricing](https://brave.com/api)) | Claude's built-in web search costs $10 per 1,000 and hides the search step inside a model call. |
| App data blogs and news | OkCupid, Hinge, Tinder and Bumble posts on their own data; news coverage of dating studies | Free to read | Tier 3 or 4: methods and samples are rarely shared. Store the quote, link, fetch date and an archived copy, not whole pages, and follow each site's terms. |
| General Social Survey (NORC) | US adults since 1972, including self-reported lifetime partner counts | [US adults since 1972, including marriage, sex frequency and lifetime partner counts](https://gss.norc.org/get-the-data.html) | A likely source for the research agent, through papers and reports that use it. Downloading the files yourself is out of scope. Top answers are extreme, so report medians beside means. |
| Columbia speed dating experiment (Fisman and Iyengar) | About 8,000 four-minute dates from 2002 to 2004. Each person rated each date on attractiveness, sincerity, intelligence, fun, ambition and shared interests, said yes or no, and said beforehand what they cared about | Free download, one CSV of about 8,400 rows | Your main said vs did data: stated priorities next to real yeses. Columbia graduate students in person, so not app users. Check the copy's terms before putting the file in the public repo. |
| How Couples Meet and Stay Together (HCMST, Stanford) | A survey of US adults on how they met their partner, both partners' education, race and religion, and whether the couple stayed together in later waves | Free download from Stanford after a short sign-up | Shows how couples actually formed and lasted. Income is a household band, not personal pay. Keep the raw files out of the public repo and follow Stanford's terms. |
| [Langfuse](https://langfuse.com/pricing) | Tracing, scores, cost per call | Hobby plan free: 50,000 units a month, 2 users | Only 30 days of history, so keep eval results in the repo. |

Out of scope: TikTok and Instagram (scraping only, against their terms), and any rating of looks from photos.

## What won't fit, and what to cut first

The project gets about 5 hours a week. If a week slips, cut in this order, top first:

1. MCP server: skip it if week 5 runs late. Nothing else depends on it.
2. Videos: one, after the freeze.
3. Reddit: skip the 2017 to 2026 batch, so the page rests on YouTube and Bluesky, and the README says so.
4. Semantic Scholar: if the key hasn't come by Jan 18, the research agent uses OpenAlex only.
5. Web source: if week 6 runs long, ship papers only and add the web source in week 7.
6. A polished front end: the Streamlit page is enough. The FastAPI endpoint is out.
7. Findings: one instead of two.

Keep these whatever happens: the public repo by Jan 17, DESIGN.md with its decision records, model routing, Langfuse tracing, the one-vs-three comparison, the research agent with its citation eval, and query-or-retrieval routing with its eval.

Other risks to know now:

- Many dating studies are paywalled, so some claims will rest on the abstract alone. The source card should say when that's the case.
- App blog posts get moved or taken down. Keep the quote, link, fetch date and an Internet Archive copy, so an answer still checks out later.
- Hand-labeling 150 items is slow and dull, roughly 3 to 4 hours. Split it across weeks 3 and 4.
- One batch collected once is enough; no weekly refresh pipeline.
