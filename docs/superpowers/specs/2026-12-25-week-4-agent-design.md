# Week 4: Reddit rows, one agent and a Streamlit page

Status: approved (Dec 25, 2026)

## Goal

Ask a relationship question on a local Streamlit page and get a chart, counts and linked quotes, with
what people say kept apart from what people do. Done when the 10 questions below each come back with
a chart and sources, or say plainly that the data can't answer.

**Not in week 4:** splitting into several agents, deployment and the MCP server (week 5), the research
agent (week 6), search over post text (week 8).

## Part 1: data

### Which Reddit posts

- **2017 to 2026 only**, from the Arctic Shift posts, the same number from each year.
- **Not Webis (2006 to 2016).** Its posts have no dates, 80% are from r/relationships, and they run 2.7
  times as long. A gap between the two archives could come from the subreddit or the length as easily as
  from the decade.
- **Skip r/Tinder and r/hingeapp.** In the pilot, 131 of their posts gave 10 rows; the other 369 gave 381.
- **About 7,500 posts**, which should give about 7,700 rows.

### What the pilot showed (500 posts, Sonnet 5.6, current prompt)

| Measure | Result |
|---|---|
| Cost | $1.30, or $2.60 per 1,000 posts |
| Posts with at least one row | 204 (41%) |
| Rows | 391 |
| Rows in `other` | 154 (39%) |
| Rows where the speaker states a gender | 245 (63%), against 7% on YouTube and Bluesky |
| Claims about one particular person only | about half of 148, by a rough word match |

These rows have not been scored against labels, so their accuracy on Reddit is unknown.

### `about`: a second step, not a schema change

Counts can't split claims by who they describe: "women want a man who earns more" and "men only care about
looks" differ only in their quotes. Each claim needs to say who it's about: `women`, `men` or `unclear`
(both, or a gender nobody can tell). One particular person counts by their gender.

- **Dropped on Dec 25: separate tags for `people` and `one_person`.** In the 53 eval claims, all 7 drafted as one
  person had a clear gender. The cost: a story about one ex counts beside "women only date tall guys". That was 7 of 53
  claims on YouTube and Bluesky but about half in the Reddit pilot, so a page showing Reddit claims has to say so.
- **Chosen: a separate step after extraction.** It reads each saved claim's quote, with its post and
  video title for context, and adds the tag, stored apart from the extraction files. The extraction prompt, labels and scores stay exactly as they are, no
  post is extracted again, and it works on rows from Sonnet or Qwen.
- **Rejected for now:** a new field in the extraction prompt. It changes the prompt version, so the precision
  and recall figures would have to be measured again, and the Qwen tuning under way would be for an old prompt.
- **Why it gets the post too:** most quotes name their subject, but in 30 read by hand a few didn't ("They stay
  with them for the lifestyle benefits"). When the post doesn't settle it either, the tag is `unclear`.
- **Cost:** 1,793 claims are saved today, so roughly $1 with Sonnet.
- **Its own score:** tag by hand the 53 claims already in the eval labels, then report the share tagged right.

### On hold

- **Topics `commitment` and `dating_behavior`.** They would cover about 90 of the pilot's 154 `other` rows. The
  topics stay frozen; `other` rows can be sorted later the same way, from their quotes.

### The Reddit batch: Claude Sonnet 5.6 (decided Dec 25, 2026)

- **Why not Qwen:** two long sessions of prompt tuning took it from F1 0.71 to 0.80 on the test posts, against Sonnet's 0.85, and
  the second added nothing. Sonnet costs about $20 for the batch, is already in the pipeline, and wrote the YouTube
  and Bluesky rows, so a gap between sources can't come from two models.
- **Effort stays low** unless a small test shows a clear gain (plan, Task 7). The saved rows were made at low.
- **50 Reddit posts get labeled first**, now to know how far to trust the rows, not to pick the model.

Part 2 doesn't wait for any of this. It starts on the 3,080 rows already saved.

## Part 2: functions, agent, page

### Approaches considered

| Approach | For | Against |
|---|---|---|
| **Fixed functions (chosen)** | Easy to test; the same functions serve the page, the evals and the MCP server | Can't answer a question no function covers |
| The agent writes SQL | Covers more questions | A query can run and still be wrong; needs a checker first |

### Functions (`queries.py`)

Plain, read-only functions. Each returns its rows, the number of posts behind them and the filters used.

| Function | Answers |
|---|---|
| `count_preferences(filters, group_by)` | How many posts state something, and how many call it a dealbreaker |
| `get_quotes(filters, limit)` | Quotes with post id, link, date and platform |
| `survey_share(question, by)` | Weighted shares from HCMST, for an allowed list of columns |
| `speed_dating_stated_vs_chosen(gender)` | What people said mattered, beside what went with a yes |
| `data_coverage()` | What the data holds, by platform and year |

Filters: topic, stance, dealbreaker, speaker gender, platform, years, and `about` for claims. Counts are
of posts, not rows, so one long post can't count twice.

### Agent (`agent.py`)

- One model in a tool-calling loop over those five functions, with a cap on the number of calls.
- **The model never types a number into the chart.** It returns a headline, which results to show, which quote
  ids to use and a caveat. Code draws the chart and quotes from the function results.
- Code checks that every number in the headline appears in a result and every quote id was returned.
  A failed check shows on the page. Week 5's checker builds on this.
- **Thin data:** under 30 posts, the answer says so. Today that includes height: 25 posts state a height
  preference, and 5 call it a dealbreaker.
- Quote text is untrusted: it goes to the model inside delimiters, as in extraction.
- Every model and tool call is traced in Langfuse, without post text.
- The model is one setting: Qwen while building, Claude for reported results.

### Page (`app.py`)

```
[ Ask ]  [ Query ]  [ Sources ]

  How often is height a dealbreaker?                        [Ask]

  <headline>
  WHAT PEOPLE SAY   chart · n posts · years
     "quote" - YouTube, 2024 (link)
  WHAT PEOPLE DO    chart · survey, year, sample size
  Caveat: <thin data, who the sample covers>
```

- **Ask:** the agent answers a whole question.
- **Query:** pick filters, see counts and a chart. No model involved.
- **Sources:** the posts behind a number.

### Ten questions

1. How often do people call height a dealbreaker?
2. What do people most often call a dealbreaker?
3. Do women and men name different dealbreakers? (needs the Reddit batch)
4. What do people say about who should pay on dates?
5. What do people claim women want, and what do they claim men want? (needs the `about` step)
6. Have people's dealbreakers changed since 2017? (needs the Reddit batch)
7. What share of married people have sex once a month or less?
8. How do couples meet?
9. Do people choose looks more than they say they do?
10. What do people in Japan want in a partner? (should answer: the data can't say)

### Testing

- Each function against a small database built in the test, with counts worked out by hand.
- The number and quote checks, with a made-up number and a quote id that was never returned.
- The agent loop with a fake model, so tests cost nothing.
- The 10 questions, run for real and read by hand.

## Left to the builder

- Whether one client can serve both Qwen in LM Studio and Claude. Test Qwen's tool calling first.
- Chart types and the page's look.
