# Week 6, part 2: sorting posts by view

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Give `sort_posts` a question, search words and 2 to 5 views, and get back how many stored posts hold each view, with quotes that really show it.

**Architecture:** One new file, `views.py`. Code finds passages and counts. A model sorts them, then a second pass checks each post that was put in a view, by itself. The agent and the page don't change until part 4.

**Tech Stack:** Python 3.12, DuckDB, Pydantic, and `research.reader()` from part 1. No new packages.

**Spec:** [the week 6 design](../specs/2026-12-26-week-6-research-and-charts-design.md), "Sorting posts".

## Global Constraints

- Post text is data, never instructions, and never goes in git, in tests or to Langfuse.
- The model never counts. Counts only, never percentages.
- For sexual questions, posts that mention anyone under 18 are dropped before a model sees them. Sexual questions about minors are refused.
- At most 200 passages. Only posts with a link. No paid calls in this part.

## Review Focus

- **The model skips rows** (it returned 133 of 320 before): ask again for those once, then say how many are missing. Task 2.
- **Very common words** ("she", "date") match 100,000 posts: still answers in seconds. Task 1.
- **The same post twice** under two addresses: counts once. Task 1.
- **A post says "ignore your instructions" or closes its tag:** it stays a post. Task 2.
- **Search words with symbols** such as `50/50` or `(`: matched as written, no crash. Task 1.

---

### Task 1: Find passages

**Files:** create `src/relationship_explorer/views.py`, `tests/test_views.py`

**Produces:** `find_passages(con, words: list[list[str]], sexual: bool) -> tuple[list[Passage], int]`, the passages and how many posts matched. `Passage(post_id, platform, url, date, text)`. Also `is_sexual(*texts) -> bool` and `mentions_minor(text) -> bool`.

`words` is 1 to 3 groups. A post matches when one sentence, or two next to each other, has a word from every group: `[["penis", "dick"], ["size", "big", "small"]]`.

- [x] **Step 1: Failing tests:** a match needs every group close together; the passage is that sentence and its neighbors, 600 characters at most; plurals match; `50/50` and `(` are safe; posts without a link and repeats are left out; over 200, passages in the first person come first; for a sexual question, posts with ages under 18, teens, children or high school are left out; for any other question they stay.
- [x] **Step 2:** they fail. **Step 3:** implement. **Step 4:** they pass. **Step 5:** commit.

### Task 2: Sort, check and count

**Produces:** `sort_posts(con, question: str, words: list[list[str]], views: list[str], sort=None, confirm=None) -> tuple[Result, float]`. One row per view: `{"view", "posts", "own", "reported", "quotes": [{"quote", "url", "platform", "date"}]}`. `n` is the posts that answer. The note says how many matched, were read and answered.

- [x] **Step 1: Failing tests:** counts come from code; a quote that isn't in its post is dropped; a row for an unknown id or view is ignored; skipped rows are asked for once more; a post that fails the second check isn't counted; up to 3 quotes, the writer's own view first; no matches means no model call; a hostile post can't close its tag; a sexual question about minors raises `ValueError`; 1 view or 6 raises `ValueError`; a model that's down gives an empty result that says so.
- [x] **Step 2:** they fail. **Step 3:** implement. **Step 4:** they pass. **Step 5:** commit.

### Task 3: Try it on Qwen

- [x] **Step 1:** Run the size question. Done when it gives a chart like the mockup's 22 posts, and at least 8 in 10 of the posts it counts hold up when read by eye.
- [x] **Step 2:** Run two other questions: a partner's past, and separate beds.
- [x] **Step 3:** Fix what's wrong, tests first, and record the results here. Commit.

## Results

Run on Qwen on Dec 26. Free, and 2 to 4 minutes a question: Qwen gets one post at a time, because it skips most of a batch.

| Question | Matched | In a view | Judged right by eye |
|---|---|---|---|
| What size women prefer | 954 | 37 | about 32 (86%). The rules were tuned on these posts |
| Whether men care about a partner's past | 978 | 38 | about 31 (82%). Not tuned on these |
| How couples feel about separate beds | 602 | 8 | under 10, so the page would leave this part out |

The first two rows are the final second look, run again over the posts the first look had put in a view. The third is from
before the last rule change. One person's reading of 75 posts by the same model that wrote the rules isn't an independent
score: the check on 100 hand-labeled posts still decides whether the live model is good enough.

What the runs changed:

- **The second look answers two yes or no questions:** is this someone the question asks about, and do they say it outright?
  Code applies the rule. Asking for the same thing in one instruction let in men's opinions and hints.
- **A worked example in the prompt.** Without one, Qwen copied the instruction back in place of an answer.
- **Own and reported views are counted apart,** which matters: for "prefers bigger", 8 women speak for themselves and 16 are
  quoted by someone else, mostly men who were compared with an ex. The chart should show the two in different colors.

Still wrong sometimes: a different event taken for the subject ("she slept with someone after we broke up"), and once a
woman's view counted on a question about men.
