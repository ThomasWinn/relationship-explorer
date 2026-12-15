# Design

Short records of what this project does, what it refuses to do, and the numbers it has to hit. Decision records are added below as choices get made.

## Who it's for

People who want a straight answer to a relationship question in plain English, such as "How often do people say height is a deal-breaker?" or "What share of married couples rarely have sex?". Each answer keeps two kinds of evidence apart:

- **What people say:** preferences and claims pulled from YouTube comments and Reddit posts, with counts, a chart and the exact quotes, each linked to its source.
- **What people do:** published studies and surveys found for the question, each with its source, year, sample size and the sentence that supports the claim.

When the data is too thin to answer, the answer says so.

It is also written for engineers and hiring managers reading the repo. The decisions are recorded here, together with the numbers behind them.

## What it must never do

- **Rate looks from photos.** No image scoring of any kind, now or later.
- **Store usernames.** Posts are kept without author names or handles. The Webis script already drops the `author` field.
- **Quote posts their authors hid from logged-out viewers.** Bluesky authors can ask for that; their posts are dropped at collection.
- **Put raw posts or transcripts in the public repo.** Downloaded and processed data stay local: `data/raw/`, `data/processed/` and `data/private/` are gitignored. The repo holds code, schemas and aggregate results, not post text dumps.

## Budgets

| Budget | Target |
| --- | --- |
| Cost per answer (USD) | TODO |
| p95 latency per answer (seconds) | TODO |

## Decision records

Each record says what was chosen, what was rejected, and the number or fact that decided it.

### Collection saves raw API responses; tables are rebuilt from them (Dec 15, 2026)

- **Chose:** every fetcher writes the API's own responses to `data/raw/` as JSONL, and `scripts/build_db.py` rebuilds `posts` and `videos` from them on every run.
- **Rejected:** writing rows straight into DuckDB. It has one step fewer, but the schema will change in week 3, and every change would mean pulling again: YouTube quota now, and X charges $0.005 a post.
- **Why it's safe to rebuild:** `post_id` is `<platform>:<the platform's own id>`, so preference rows still point at the same post after a rebuild.

### One posts table for every platform (Dec 15, 2026)

- **Chose:** YouTube comments, Bluesky posts and Reddit posts share one `posts` table (post_id, platform, thread_id, channel, url, text, posted_at, fetched_at). Video titles and descriptions go in `videos`, joined on `thread_id`.
- **Rejected:** a table per platform. Counts across platforms would need a union in every query.
- **Reddit gaps:** the corpus has no dates or thread ids. Submissions link to `reddit.com/r/<subreddit>/comments/<id>/`, but 27,115 of the 441,148 Reddit posts (6%) carry comment ids, and a comment's link needs its thread id, so those have no `url`. Week 3 can't link a quote from them to its source.

### Transcripts live in a separate private database (Dec 15, 2026)

- **Chose:** Gemini transcripts go to `data/private/transcripts.duckdb`, outside the explorer DB the app will ship. Langfuse gets token and segment counts, never transcript text.
- **Rejected:** a `transcripts` table in the explorer DB. One careless deploy would publish whole videos' worth of other people's speech.

### Speaker roles: creator or clip (Dec 15, 2026)

- **Chose:** every transcript segment is `creator` (the channel's own host, including when interviewing) or `clip` (anyone else: a person in a reacted-to clip, a street interviewee, a guest). A free-text `speaker` label tells people apart.
- **Rejected:** a third `interviewee` role. What matters downstream is whether a take is the creator's (one person's opinion, trust tier 4) or someone else's.

### Bluesky is searched half-year by half-year (Dec 15, 2026)

- **Chose:** each keyword is searched once per half-year from July 2023, 50 top posts each.
- **Rejected:** one search per keyword. Even sorted by "top", 85% of the 5,400 posts it returned were from December 2026, which would have made "what people say" mean "what people said over the holidays".

### Bluesky posts hidden from logged-out viewers are dropped (Dec 15, 2026)

- **Chose:** drop posts whose author has Bluesky's `!no-unauthenticated` label, and posts its moderation labels adult or graphic.
- **Why:** the signed-in API returns posts their authors asked to keep away from logged-out viewers, and this app would quote them publicly. A spot check of 5 stored links found one. The rule dropped 1,672 of about 6,000 posts (28%), and 106 more were labeled adult.

### X is not collected in week 2 (Dec 15, 2026)

- **Chose:** skip X this week and keep the $25.
- **Why:** pay-per-use recent search reaches back only 7 days, so every post would come from the week before Christmas; full-archive search may need an access upgrade. The keyword list in `data/keywords.txt` is ready for X when it's added.

### Videos are picked by hand from a script's shortlist (Dec 15, 2026)

- **Chose:** `scripts/shortlist_videos.py` lists the reaction channels' latest uploads and the top search results, 2 to 30 minutes long, and a person marks which to keep in `data/videos.csv`.
- **Rejected:** keeping the top results automatically. Of the first 118 candidates, several were off topic (salary surveys, "how to record street interviews").

### Transcription model: Gemini 4 Hydrogen, with Argon as challenger (Dec 15, 2026; result pending)

- **Chose:** `gemini-4-hydrogen` (the model Google's YouTube examples use) transcribes every video. `gemini-4-argon` transcribes the 10 hand-labeled videos too, and the clip-vs-creator score (share of labeled seconds given the right role) decides which one stays. Both ids are pinned; `*-latest` aliases would change under the evals.
- **Result:** TODO once the labels and both runs exist.
