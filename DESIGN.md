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
- **Put raw posts or transcripts in the public repo.** Downloaded and processed data stay local: `data/raw/`, `data/processed/` and `data/private/` are gitignored. The one exception is the HCMST survey file and codebook, which their license lets anyone share. The repo holds code, schemas and aggregate results, not post text dumps.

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
- **Reddit gaps:** Webis has no dates or thread ids. Submissions link to `reddit.com/r/<subreddit>/comments/<id>/`, but 27,115 of the 441,148 Reddit posts (6%) carry comment ids, and a comment's link needs its thread id, so those have no `url`. Week 3 can't link a quote from them to its source.

### Reddit from 2017 on comes from the Arctic Shift archive (Dec 16, 2026)

- **Chose:** sample the Arctic Shift archive from January 2017: the first 100 posts after the 1st and after the 15th of each month, in the 8 subreddits of `data/arctic_subreddits.txt`. Only the id, subreddit, title, text, date, NSFW flag, score and comment count are requested, never the author. Removed, deleted, NSFW and moderator posts are dropped before saving.
- **Why:** Webis stops in 2016, before Hinge's relaunch and Bumble's growth, and with every other source from 2023 on, any difference between Reddit and YouTube was also a difference of a decade.
- **Rejected:** Reddit's own API (new apps have needed Reddit's approval since November 2025, and outside reports say new requests closed on October 31, 2026), and reading Reddit through Claude in Chrome (the extension refuses reddit.com, and Reddit's terms bar automated collection).
- **Result:** 82,754 posts from January 2017 to November 2026, between 6,206 (2022) and 10,259 (2024) a year, after removed posts and repeats were dropped. Webis still supplies 439,642, so a count pooled over all Reddit posts is mostly 2006 to 2016.
- **Caveat:** the archive keeps posts their authors deleted later, and there's no way to tell which. Moderators remove many posts before anyone reads them: 91 of 100 posts on one day in r/dating had no text left.

### Repeated Reddit text is kept once (Dec 16, 2026)

- **Chose:** when the same Reddit text appears under two ids, the build keeps the earliest copy (Webis rows have no date, so they win).
- **Why:** 1,506 Webis posts (3,477 once Arctic Shift was added) were word-for-word copies of another, mostly the same person posting a story to both r/relationships and r/relationship_advice; the largest group, 75 copies, looks like a moderator's form reply. Counted as they were, one person's post would count twice.
- **Rejected:** the same rule for YouTube and Bluesky, where short identical comments ("Facts") usually come from different people.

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
- **Picked:** 50 of the 118 (11.8 hours): 22 from the reaction channels (8 Alexander Grace, 8 Darius M, 6 Hec Speaks) and 28 search results. Dropped: off-topic videos, subtitled interviews whose speech isn't English (Korean, Japanese, Hindi, Russian, Chinese), most advice talks, and near-duplicate "would you date a short guy" videos.

### Transcription model: Gemini 4 Hydrogen on paid credit, at reduced settings (Dec 16, 2026; accuracy pending labels)

- **Chose:** `gemini-4-hydrogen` on $10 of prepaid credit, at low media resolution, one frame every 5 seconds and low thinking. It transcribed 47 of the 50 picked videos (10.8 hours of video) for about $6.70.
- **Why paid:** on the free tier, Hydrogen accepted video requests but never answered (three tries, 3 to 16 minutes each), and `gemini-3.5-flash`, `3.7-flash` and `3.8-flash` answered "high demand". `gemini-4-argon`, the planned challenger, is no longer offered to new users, and `gemini-4-neon` and `gemini-4-carbon` aren't on the free tier.
- **Why these settings:** on a 10-minute Hec Speaks video, one frame every 5 seconds with low thinking matched full Hydrogen on 99% of seconds, with speaker changes at the same moments, for $0.10 instead of $0.16. Fewer frames made almost all the difference; low thinking cut thought tokens only from 3,960 to 3,574. `gemini-3.6-flash` also matched on 99% of seconds but merged short turns, so its speaker changes landed a median 6 seconds off.
- **Not transcribed:** 3 videos (a Diary of a CEO clip, a Darius M video and a Desirable Truth video) that Gemini stopped twice each with "RECITATION", its check against reproducing text that already exists. Their comments are still collected. Asking for a paraphrase would get past the check but lose the exact words.
- **Result (provisional, Dec 19, 2026):** on 4 hand-labeled videos, all Alexander Grace, Hydrogen gave the right role to 95.2% of 2,397 labeled seconds (91.0% to 98.8% per video), and its speaker changes fell a median 1 second from the labels.
  - **Mix-ups:** 65 seconds (2.7%), and 64 of them were within 3 seconds of a switch.
  - **Pauses:** another 49 seconds (2.0%) were pauses Gemini left untranscribed, which the score counts as wrong.
  - No stretch of 8 seconds or more went to the wrong person.
- **Model comparison (Dec 19, 2026):** three challengers transcribed the same 4 videos' first 10 minutes (`--first-minutes 10`), with the same prompt and settings:

  | Model | Right role | On seconds it transcribed | Untranscribed | Cost per 10 min |
  |---|---|---|---|---|
  | `gemini-4-hydrogen` | 95.2% | 97.2% | 2.0% | $0.088 |
  | `gemini-3.6-flash` | 95.0% | 97.6% | 2.7% | $0.036 |
  | `gemini-4-neon` | 93.6% | 97.7% | 4.3% | $0.208 |
  | `gemini-3.5-flash-lite` | 91.7% | 94.7% | 3.2% | $0.022 |

  - **Kept:** Hydrogen. It ties for best, and the 47 transcripts already exist.
  - **The top three are a tie on who is talking:** within half a point on the seconds they transcribed, which is noise on 4 videos. Neon, the priciest, scores lower overall because it leaves more pauses untranscribed.
  - **Flash-lite mixes up speakers about twice as often.**
  - **For new videos:** `gemini-3.6-flash` is as accurate at 40% of the cost, until its price reportedly doubles to Hydrogen's on January 1, 2027.
  - **Caveats:** prices are from third-party pricing pages. The comparison measures roles, not whether the words are right.
- **Still open:** Darius M and Hec Speaks, whose formats differ, aren't labeled yet. Label 2 of each before quoting from transcripts.

### Preferences say "dealbreaker" yes or no, and "doesn't matter" is a stance (Dec 19, 2026)

- **Chose:** a yes/no `dealbreaker` field in place of `strength` (`must_have` / `nice_to_have`). It's the word people use, and the question the app answers ("how often is height a dealbreaker?"). It stays empty for claims, which describe other people.
- **Chose:** a fourth stance, `indifferent`, for "height doesn't matter to me", beside `wants`, `avoids` and `claims`.
- **Rejected:** labeling "doesn't matter" posts as having no preference. The explorer would then count only people who care, and overstate how much everything matters.
- **Cost:** none. The `preferences` table was still empty, and the build now reloads it from the saved extraction files, so later schema changes don't mean extracting again.

### Two topics added before labeling: looks, race or ethnicity (Dec 19, 2026)

- **Chose:** `looks` and `race_or_ethnicity` join the 15 topics.
- **Why:** of about 30 preferences in the 50 tuning posts, about 8 fit no topic: 3 on race or ethnicity, 2 on looks. That's over a quarter in `other`, against the 15% that would trigger a review. Adding them before the drafts means no relabeling later.
- **Frozen (Dec 21):** after the tuning labels, `other` held 6 of 30 rows with no theme in common, so the 17 topics were frozen as they are before the test posts were labeled.
- **Open (Dec 23):** in the full run, 954 of 3,080 rows (31%) are `other`, past the 15% mark. A sample shows three themes no topic covers: commitment and marriage, opting out of dating, and how people behave while dating (texting, ghosting, keeping options open). New topics would mean relabeling the eval set, so it waits for week 4, when Reddit's rows show whether the same themes lead there too.
- **Still open (Dec 25):** 40% of the Reddit batch's rows are `other` too (3,090 of 7,638).

### The extraction eval draws 70% of its posts from keyword-flagged ones (Dec 19, 2026)

- **Chose:** each split takes 70% of its posts from the 2,570 YouTube and Bluesky posts (22%) a keyword filter flags, and 30% from the rest, each post weighted by how many it stands for. See `evals/extraction/README.md`.
- **Rejected:** a plain random draw. About 6 of 50 random posts stated a preference, so 100 test posts would have held about 12, too few to tell three models apart: each miss would move recall by about 8 points.
- **Why the weights:** the filter misses some preferences and flags noise. In the first draw it caught 4 of the 6 preference posts, and it flagged "dealbreaker" in a post about a politician. Sampling both groups and weighting them keeps the score about all posts, not only the ones the filter likes.

### Embeddings: bge-small-en-v1.5, run on the CPU (Dec 19, 2026; quality not yet measured)

- **Chose:** `BAAI/bge-small-en-v1.5` through fastembed (ONNX, no PyTorch, 67 MB): 384 numbers per post. The deployed app will embed each question with the same model.
- **Why small:** the app has to embed every visitor's question on Streamlit's free CPU, and storage grows with the numbers per post. All 533k posts would take about 0.8 GB at 384 numbers, against 2.2 GB at bge-large's 1,024.
- **Rejected for now:** bge-large, for the storage and slower start. An embedding API, which would cost money and need a key for every question.
- **Result:** the 11,441 YouTube and Bluesky posts took 31 seconds and make an 18.5 MB file.
- **Spot check (4 questions, top 5 posts each):**
  - The money and height questions mostly found posts on their topic: 4 and 3 of 5.
  - "I won't date a single mom" and "my boyfriend still lives with his parents" matched surface words ("single", "my boyfriend") instead: 1 and 0 of 5. The second may simply have no matching posts among these 11,441.
- **Still open:** whether a bigger model does better on a fixed set of questions, before week 4's agent relies on search. Questions that fit a topic can go through `preferences` instead.

### Quotes are whole thoughts, one topic per row (Dec 19, 2026)

- **Chose:** a quote is the shortest complete thought that shows the preference on its own, usually the whole sentence. A thought that covers several topics becomes one row per topic, all sharing the quote. On the labeling page you tick every topic once and get the rows.
- **Why:** the app shows quotes as evidence. Under the first rule, "shortest words that carry it", a draft quoted "pays 90% of the bills" from "Women want a dude that earns 3 times what they earn, … and pays 90% of the bills": alone, it doesn't say who pays or who wants it.
- **Rejected:** one row with a list of topics. Rows that share a quote and stance already record that they were one thought. A list would need a split step before every count and score, and a stricter rule, since dealbreaker, gender and age would have to hold for every topic in the row.
- **Cost:** the prompt became v2, and Sonnet redrafted the 50 tuning posts for $0.05. No labels had been saved.

### Known gap: rows don't say who a claim is about (Dec 21, 2026)

- **What's missing:** a claim records who said it (speaker gender, when stated) but not the group it describes. "Women want a man who earns more" and "Men only care about looks" differ only in their quote text, so counts can't split claims by women and men.
- **Why it's left out for now:** in the 50 tuning drafts, 12 of 21 rows were claims, about 9 about women, 1 about men and 2 about no group. A split adds little for YouTube and Bluesky. Week 4's agent reads the quotes and can tell the group itself.
- **When to revisit:** Reddit, in week 4, where claims are likely more mixed. Adding the field then means labeling it on Reddit's own eval set. YouTube and Bluesky rows would lack it unless backfilled.
- **Closed (Dec 25):** claims now carry a tag for the group they describe. See "Claims are tagged women, men or unclear" below.

### Labels start from Opus 5.5's drafts, test posts included (Dec 21, 2026)

- **Chose:** every one of the 150 eval posts opens on the labeling page with draft labels from `claude-opus-5-5` at max effort, made with the same prompt the compared models get. The labeler corrects each draft and saves it. This replaces the plan's Sonnet drafts on the 50 tuning posts and from-scratch labels on the 100 test posts.
- **Why:** labeling speed, and the labeler's own slips. Correcting a strong draft is faster than writing labels from nothing, and catches what a tired labeler would miss.
- **Why Opus:** it's the strongest Claude model and isn't one of the three compared, so no contestant gets its own answers back as the key. Sonnet's drafts would have given Sonnet that advantage on every draft kept unchanged.
- **What it costs the comparison:** the test score measures agreement with Opus as corrected by hand, not with a labeler working alone. Where the labeler is unsure, Opus's choice tends to stay. Haiku and Sonnet share Opus's training and habits, so they likely gain from that relative to Qwen. The comparison between the two Claude models is less affected than the one with Qwen.
- **Rejected:** labeling the 100 test posts from scratch, which takes about 1.5 hours and gives the cleanest score. Claude Code reading the posts and labeling them itself: it also tunes the prompt, so its prompt changes would quietly fit the test posts. Opus runs through the API instead, and its drafts go straight to the labeling page.
- **Scoring:** the scorer leaves the draft run out, since the labels began as its answers.

### Speed dating comes from the Internet Archive's copy of the authors' release (Dec 23, 2026)

- **Chose:** the CSV and key that Fisman and Iyengar released through Andrew Gelman's Columbia page, downloaded from the Internet Archive because the page is gone. The archive recorded the same SHA-1 for the CSV in every capture from 2009 to 2023, and the download matches it.
- **Rejected:** OpenML 40536, which is reworked: 123 of the 195 columns, binned copies added, and no `iid` or `pid`, so the two sides of a date can't be paired and nothing can be counted per person. Kaggle's copies need a sign-in and can't be checked against Columbia's file.
- **Terms:** there's no license, only the authors' wish that the data be "available to all". The raw files stay out of the repo.

### HCMST: the 2017 survey and its follow-ups, not the 2009 panel (Dec 23, 2026)

- **Chose:** Stanford's 2017-2022 file. It has one row for each of the 3,510 people surveyed in 2017, and the same row says whether their relationship lasted to 2020 and 2022. `couples` keeps all 3,510, including the 648 who were single in 2017, because their answers cover dating and app use in the past year.
- **Rejected:** the 2009-2015 panel of 4,002 adults. It was fielded before Tinder launched (2012), comes as separate files with different variable names, and would mainly add a comparison of how couples met in 2009 and 2017.
- **Why it matters:** the posts the explorer weighs are mostly from the app era. In 2017, 70 of the 3,394 people asked how they met their partner (or last partner) said through a phone app, and 191 through a dating site.
- **Terms:** Open Data Commons Attribution 1.0, plus Stanford's data use agreement (cite it, charge no fee, don't identify anyone, tell the contact person about work that uses it). The data file and codebook (4.6 MB) are committed in `data/raw/hcmst/`.

### What counts as a preference: stated preferences and claims (Dec 19, 2026)

- **Chose:** a row for each preference a post states (wants, avoids, or "doesn't matter to me") and each claim about what other people want or do in dating, each tied to one of 17 topics. Reactions, insults, questions and plain descriptions give nothing.
- **Why:** claims are most of what people say about dating online ("women only swipe on tall guys"), and they're what the explorer tests against the surveys. Leaving them out would keep the rows that are easiest to label and drop the ones the app exists to check.
- **The definition is one text:** the labeling guide in `evals/extraction/README.md`. The extraction prompt is built from it, so the labeler and the models follow the same words, and any edit to it gives the prompt a new version.

### Eval labels are stored as hashed ids and character offsets (Dec 19, 2026)

- **Chose:** `evals/extraction/labels.jsonl` keeps each post as `sha256(post_id)[:16]` and each quote as start and end offsets into the post's text. The scorer rebuilds texts and quotes from the local database.
- **Why:** the repo goes public in week 5. Post text can't go in it, and Bluesky post ids contain the author's DID. The labels can be published as they are.
- **Cost:** someone without the raw data can read the scores but not check a label against its post.

### Post text is data, never instructions (Dec 19, 2026)

- **Chose:** each post goes inside a `<post>` tag under a short id, and the prompt says a post that tells the model to ignore its instructions is just a post that states no preference. Output must match a fixed schema, every quote must be a substring of its own post, and rows that fail are dropped and counted as rejected. A test sends an injected post through the pipeline.
- **Why:** the posts are written by strangers, and the extracted rows feed charts. A post that steers the model can at most give that one post wrong rows, which the quote check makes hard to fabricate and the rejected count makes visible.
- **Rejected:** screening posts for injection text first. Posts that quote prompts or talk about AI are ordinary data here, and a screen would drop them.

### Extraction prompts: one for Claude models, one for Qwen (Dec 23, 2026)

- **Chose:** the Claude models share one prompt, the instructions plus the labeling guide (`v4-9af998`). Qwen, from another family, gets the same guide plus a five-step checklist for mistakes only it made (`q2-edabc2`), and with thinking on, the output schema in the prompt as well (`q2t-ade06d`).
- **How it was tuned:** up to three rounds per prompt, on the 50 tuning posts only. Each round ran every model, read its misses with `--diff`, and added only rules a human labeler would also get, for mistakes that two or more models made on two or more posts. Examples are invented, on other topics and wording than the posts that prompted them. Round 3 moved nothing and was dropped, so the final prompts are round 2's.
- **Rules added to the guide:** a claim doesn't need the word "want"; what others did with the speaker is a claim, but the speaker describing themselves isn't; liking someone for a trait is a preference for it; one sentence can hold two stances on a topic; quoting the person in the video still makes a claim.
- **Tuning F1, round 0 to round 2:** Haiku 5.5 0.72 to 0.73, Sonnet 5.5 0.745 to 0.852, Qwen 0.61 to 0.69 (0.79 with thinking).
- **Fixes to how Qwen is called, not counted as rounds:** one post per request, since it stopped after a post or two of 20; answers read from `reasoning_content`, where LM Studio files them; and thinking at temperature 0.6 with an 8,000-token cap, since at 0 it looped without end on one post.
- **Rejected:** tuning posts' own words as examples (the model gets those posts right from the answer, and the guide is public); letting a model rewrite the prompt automatically (it fits 50 posts quickly); one prompt for every family (the comparison would measure the prompt as much as the model).
- **Limits:** the tuning posts hold 30 rows, so a round's gain is partly noise and partly fit. Sonnet 5.5 shows it: 0.852 on the tuning posts, 0.660 on test.

### Extraction model: Claude Sonnet 5.6 at low effort (Dec 23, 2026)

- **Chose:** `claude-sonnet-5-6`, effort low, with the Claude prompt `v4-9af998`, for the YouTube and Bluesky posts. The full run of 11,441 posts cost $11.05 and gave 3,080 rows, with no failed requests. In SQL, every quote is a substring of its post.
- **The rule, set before the test set was scored:** precision at least 0.85 and recall at least 0.70 on the 100 test posts, then the cheapest model that isn't clearly behind the best F1, meaning the 95% range of its gap, over 2,000 paired resamples of the posts, stays below zero.

| Model (test posts) | F1 [95% range] | Precision | Recall | Fresh-check precision | $ per 1k posts* |
|---|---|---|---|---|---|
| Opus 5.6 | 0.862 [0.79, 0.93] | 0.979 | 0.770 | 0.88 to 1.00 | 1.65 |
| **Sonnet 5.6** | **0.850 [0.79, 0.91]** | **0.923** | **0.787** | **0.77 to 0.97** | **1.13** |
| Qwen 4 35B-A3B, thinking | 0.713 [0.60, 0.81] | 0.900 | 0.590 | 0.70 to 0.86 | 0 (about 8 s a post) |
| Sonnet 5.5 | 0.660 [0.52, 0.79] | 0.889 | 0.525 | 0.79 to 0.91 | 0.60 |
| Haiku 5.5 | 0.650 [0.52, 0.77] | 0.661 | 0.639 | 0.54 to 0.70 | 0.05 |
| Qwen 4 35B-A3B | 0.536 [0.38, 0.67] | 0.722 | 0.426 | 0.38 to 0.59 | 0 |

\* On the 200 fresh posts, which look like the corpus. The fresh check ranges count the judge's "unsure" rows as wrong, then as right.

- **Why Sonnet 5.6:** it and Opus 5.6 are the only models past both bars. Its gap to Opus is −0.012 [−0.09, +0.07], within noise, and it costs about 30% less.
- **Rejected:** Opus 5.6, the best F1 and the only model with no wrong rows in the fresh check, at about 45% more and not clearly better; it's the pick if precision matters more than cost. Sonnet 5.5, Haiku 5.5 and both Qwen settings are clearly behind. Haiku would put about a third wrong rows into the corpus. Qwen with thinking is free but misses 4 of every 10 rows and needs 13 to 25 hours on this Mac.
- **Caveats:** the labels began as Opus 5.5's drafts, so Claude models, and Opus most, have an edge over Qwen. Sonnet 5.6 and Opus 5.6 were released Dec 21 and got the Claude prompt as tuned on Haiku and Sonnet 5.5, with no rounds of their own. The fresh-check judge is a Claude session, blind to which model wrote each row but perhaps partial to Claude's style.
- **For week 4:** Reddit has 522,396 posts, 46 times as many. At the fresh-set rate, Sonnet 5.6 would cost about $590 there, or about half that through the Batch API, and Haiku about $26. The choice between a cheaper model, batch pricing, and a filter that drops posts unlikely to state a preference belongs to week 4's routing comparison.

### The Reddit batch: 7,500 posts from 2017 on, not graded (Dec 25, 2026)

- **Chose:** 750 posts a year from 2017 to 2026, drawn at random from the Arctic Shift posts, without r/Tinder and r/hingeapp. Sonnet 5.6 at low effort read them with the same prompt as the other posts. The even split keeps one busy year from leading a comparison over time.
- **Result:** every post was answered, for $24.47 ($3.26 per 1,000 posts). 3,979 posts gave 7,638 rows, and every quote is in its post. 138 rows were rejected on the way in.
- **Not measured:** Sonnet's precision and recall on Reddit. The 0.92 and 0.79 come from YouTube comments and Bluesky posts, which are shorter. 50 Reddit posts are set aside, so a score can still be made.
- **Rejected:** all 522,396 Reddit posts, about $1,700 at this rate, and the Webis posts, which stop in 2016 and carry no dates.

### Claims are tagged women, men or unclear (Dec 25, 2026)

- **Chose:** a second, short pass over the claims only, with Sonnet 5.6. It matched 51 of 53 tags corrected by hand (96%). A claim about one person counts under that person's gender, and the page says so when such stories are in a count.
- **Result:** 4,100 of 4,991 claims are tagged: all 1,793 from YouTube and Bluesky, and 2,307 of 3,198 from Reddit, taken in random order until the budget ran out. The other 891 show as "not tagged". Tagging cost $5.56.

### Counts by year warn when platforms are mixed (Dec 25, 2026)

- **The problem:** asked whether dealbreakers have changed since 2017, the agent reported a rise. Within Reddit the share is roughly flat, 22% to 30%. YouTube and Bluesky posts only enter in later years, so the mix had changed, not the people.
- **Chose:** a count by year that spans platforms returns a note saying so and suggesting one platform. The agent now reads the note and says a trend is hard to see.
- **Limit:** the code checks that an answer's numbers are in its results. It can't check that a sentence describes them correctly. One of the ten test answers said men and women both rated looks highest, when women gave intelligence more points. Week 5's checker is meant to catch this kind of mistake.

### Launch with a research agent, and without the one-vs-three comparison (Dec 26, 2026)

- **Chose:** build the research agent before the launch, and answer every question in two parts: what people say online, and what studies show. Shares of posts come out of the answers, because "39% call it a dealbreaker" sounds like a fact about everyone when it rests on 31 posts.
- **Put off:** the 40-question comparison of one agent and three, about $10 to $15 at a guess. The planner and checker are built but not used by the page. On ten questions with Qwen they caught real mistakes and raised false alarms, and a typical answer took 78 seconds instead of 41. That doesn't show which design is better, so this project makes no claim about it yet.
