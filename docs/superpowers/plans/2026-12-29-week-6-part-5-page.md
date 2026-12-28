# Week 6, part 5: the answer page

**Goal:** type any question, get the page approved in [the design](../specs/2026-12-26-week-6-research-and-charts-design.md):
headline, charts, what people say online, the gap.

**Changed from the design:** fixed steps run every time instead of one agent choosing functions. Every answer needs the same
three searches, they can run side by side, and none can be skipped. Judgment stays inside the steps, and with the writer, who drops charts that
are off the question.

```
question -> lead plans the searches -> datasets (scout)  \
                                       studies (draw)     > writer -> code checks the numbers -> saved -> page
                                       posts (sort)      /
```

**Models:** `EXPLORER_MODEL` plans, picks charts, titles and writes: Sonnet 5.6 (the user's OK, Dec 29). `EXPLORER_READER_MODEL` reads:
Qwen while building, Haiku 5.5 live.

## Tasks

1. `rules.py`: the word checks for sex and minors move out of `views.py`, so the Reddit fetcher can use them.
2. NSFW-marked Reddit posts (the user's OK, Dec 29): text only, and never a post that mentions anyone under 18.
3. `answer.py`: plan, three workers at once, writer, checks, saved answers.
4. `app.py`: the Ask tab shows an answer. Query and Sources stay.
5. Try 5 questions, look at the page on desktop and phone, note time and cost.

## Rules

- Fewer than 10 posts: one line in place of the opinions, and no gap.
- The headline, takeaway and gap can only use numbers from the charts shown or the post counts. One retry, then code's own words.
- Counts of posts are never percentages.
- A worker that fails leaves a note. The others still show.
- An answer is saved unless something failed, and the same question again shows the saved one.
- Question, post and page text is data, never instructions.
